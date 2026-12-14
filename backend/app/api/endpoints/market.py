from fastapi import APIRouter, Depends, Form, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import or_, and_
from typing import List, Optional
from pydantic import BaseModel

from app.api.deps import get_db, get_current_user, get_current_user_optional
from app.models.users import User, ProProfile
from app.models.esports import Team, Contract, ContractState, TransferOffer, TransferOfferState
from app.schemas.esports import TeamResponse, ContractOffer, TransferOfferCreate, ContractResponse, TransferOfferResponse, ContractRenegotiateRequest
from app.schemas.user import ProProfileResponse

router = APIRouter()

class MarketPlayerResponse(BaseModel):
    pro: ProProfileResponse
    team: Optional[TeamResponse] = None
    contract: Optional[ContractResponse] = None

    class Config:
        from_attributes = True

from datetime import date

@router.get("/players", response_model=List[MarketPlayerResponse])
async def get_market_players(
    search: Optional[str] = None,
    filter_status: Optional[str] = None, # "free", "team", "all"
    roles: Optional[str] = None,
    min_age: Optional[int] = None,
    max_age: Optional[int] = None,
    team_name: Optional[str] = None,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db)
):
    my_team_id = None
    if current_user and current_user.owner_profile:
        my_team_result = await db.execute(select(Team).where(Team.owner_id == current_user.owner_profile.id))
        my_team = my_team_result.scalars().first()
        if my_team:
            my_team_id = my_team.id

    query = select(ProProfile).options(
        selectinload(ProProfile.user)
    )

    if search:
        query = query.where(
            or_(
                ProProfile.nickname.ilike(f"%{search}%"),
                ProProfile.full_name.ilike(f"%{search}%")
            )
        )

    result = await db.execute(query)
    pros = result.scalars().all()

    role_list = roles.split(",") if roles else []
    today = date.today()

    response_list = []
    for pro in pros:
        if pro.birth_date:
            age = today.year - pro.birth_date.year - ((today.month, today.day) < (pro.birth_date.month, pro.birth_date.day))
            if min_age is not None and age < min_age:
                continue
            if max_age is not None and age > max_age:
                continue

        if role_list:
            if not pro.roles_in_game or not any(role.value in role_list for role in pro.roles_in_game):
                continue

        contract_result = await db.execute(
            select(Contract).options(selectinload(Contract.team).selectinload(Team.owner))
            .where(
                Contract.pro_id == pro.id,
                Contract.status == ContractState.ACTIVE,
                Contract.is_deleted == False,  # noqa: E712 - contratos dados de baja no cuentan
            )
        )
        active_contract = contract_result.scalars().first()

        has_team = active_contract is not None
        if filter_status == "free" and has_team:
            continue
        if filter_status == "team" and not has_team:
            continue

        team_data = active_contract.team if active_contract else None

        if my_team_id and team_data and team_data.id == my_team_id:
            continue

        if team_name and team_name.strip():
            if not team_data or team_name.lower() not in team_data.name.lower():
                continue

        response_list.append(MarketPlayerResponse(pro=pro, team=team_data, contract=active_contract))

    return response_list

@router.post("/offer/renegotiate")
async def offer_renegotiate(
    req: ContractRenegotiateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not current_user.pro_profile:
        raise HTTPException(status_code=403, detail="Only pro players can initiate renegotiation")

    user_perms = [p.name for p in current_user.all_permissions]
    has_admin = any(r.name == "Admin" for r in current_user.roles)
    if not has_admin and "negotiate_salary" not in user_perms:
        raise HTTPException(status_code=403, detail="You lack the 'negotiate_salary' permission.")

    active_contract_result = await db.execute(
        select(Contract)
        .where(
            Contract.pro_id == current_user.pro_profile.id,
            Contract.status == ContractState.ACTIVE,
            Contract.is_deleted == False,  # noqa: E712 - contratos dados de baja no cuentan
        )
    )
    active_contract = active_contract_result.scalars().first()

    if not active_contract:
        raise HTTPException(status_code=400, detail="You don't have an active contract to renegotiate")

    new_contract = Contract(
        team_id=active_contract.team_id,
        pro_id=current_user.pro_profile.id,
        salary=req.salary,
        duration_months=active_contract.duration_months,
        buyout_clause=active_contract.buyout_clause,
        start_date=active_contract.start_date,
        end_date=active_contract.end_date,
        status=ContractState.PENDING,
        is_renegotiation=True
    )
    db.add(new_contract)
    await db.commit()
    return {"message": "Renegotiation offer sent to team owner."}

@router.post("/offer/contract")
async def offer_contract(
    offer: ContractOffer,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not current_user.owner_profile:
        raise HTTPException(status_code=403, detail="Only team owners can offer contracts")

    user_perms = [p.name for p in current_user.all_permissions]
    has_admin = any(r.name == "Admin" for r in current_user.roles)
    if not has_admin and "send_contracts" not in user_perms:
        raise HTTPException(status_code=403, detail="You lack the 'send_contracts' permission.")

    team_result = await db.execute(select(Team).where(Team.owner_id == current_user.owner_profile.id))
    team = team_result.scalars().first()
    if not team:
        raise HTTPException(status_code=400, detail="You don't have a team yet")

    new_contract = Contract(
        team_id=team.id,
        pro_id=offer.pro_id,
        salary=offer.salary,
        duration_months=offer.duration_months,
        buyout_clause=offer.buyout_clause,
        start_date=offer.start_date,
        end_date=offer.end_date,
        status=ContractState.PENDING
    )
    db.add(new_contract)
    await db.commit()
    return {"message": "Contract offer sent to player."}

@router.post("/offer/transfer")
async def offer_transfer(
    offer: TransferOfferCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not current_user.owner_profile:
        raise HTTPException(status_code=403, detail="Only team owners can make transfer offers")

    user_perms = [p.name for p in current_user.all_permissions]
    has_admin = any(r.name == "Admin" for r in current_user.roles)
    if not has_admin and "manage_transfers" not in user_perms:
        raise HTTPException(status_code=403, detail="You lack the 'manage_transfers' permission.")

    team_result = await db.execute(select(Team).where(Team.owner_id == current_user.owner_profile.id))
    team = team_result.scalars().first()
    if not team:
        raise HTTPException(status_code=400, detail="You don't have a team")

    if team.id == offer.to_team_id:
        raise HTTPException(status_code=400, detail="Cannot transfer to your own team")

    new_offer = TransferOffer(
        from_team_id=team.id,
        to_team_id=offer.to_team_id,
        pro_id=offer.pro_id,
        amount=offer.amount,
        proposed_salary=offer.proposed_salary,
        proposed_duration_months=offer.proposed_duration_months,
        proposed_buyout_clause=offer.proposed_buyout_clause,
        status=TransferOfferState.PENDING
    )
    db.add(new_offer)
    await db.commit()
    return {"message": "Transfer offer sent to team owner."}

@router.get("/my-offers")
async def get_my_offers(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result_dict = {"transfers": [], "contracts": []}

    if current_user.owner_profile:
        team_result = await db.execute(select(Team).where(Team.owner_id == current_user.owner_profile.id))
        team = team_result.scalars().first()
        if team:
            transfers_result = await db.execute(
                select(TransferOffer)
                .options(selectinload(TransferOffer.pro), selectinload(TransferOffer.from_team), selectinload(TransferOffer.to_team))
                .where(or_(TransferOffer.from_team_id == team.id, TransferOffer.to_team_id == team.id))
            )
            result_dict["transfers"] = transfers_result.scalars().all()

            contracts_result = await db.execute(
                select(Contract)
                .options(selectinload(Contract.pro), selectinload(Contract.team).selectinload(Team.owner))
                .where(Contract.team_id == team.id)
            )
            result_dict["contracts"] = contracts_result.scalars().all()

    if current_user.pro_profile:
        contracts_result = await db.execute(
            select(Contract)
            .options(selectinload(Contract.team).selectinload(Team.owner), selectinload(Contract.pro))
            .where(Contract.pro_id == current_user.pro_profile.id)
        )
        result_dict["contracts"] = contracts_result.scalars().all()

    return result_dict

@router.put("/offer/transfer/{offer_id}")
async def update_transfer_offer(
    offer_id: int,
    status: TransferOfferState,
    amount: Optional[float] = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not current_user.owner_profile:
        raise HTTPException(status_code=403, detail="Only team owners can update transfer offers")

    user_perms = [p.name for p in current_user.all_permissions]
    has_admin = any(r.name == "Admin" for r in current_user.roles)
    if not has_admin and "manage_transfers" not in user_perms:
        raise HTTPException(status_code=403, detail="You lack the 'manage_transfers' permission.")

    team_result = await db.execute(select(Team).where(Team.owner_id == current_user.owner_profile.id))
    team = team_result.scalars().first()
    if not team:
        raise HTTPException(status_code=400, detail="You don't have a team")

    offer_result = await db.execute(select(TransferOffer).where(TransferOffer.id == offer_id))
    offer = offer_result.scalars().first()

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")

    if offer.to_team_id != team.id and offer.from_team_id != team.id:
        raise HTTPException(status_code=403, detail="Not your offer to update")

    from app.services.states.context import TransferOfferContext
    context = TransferOfferContext(offer, db)
    await context.transition_to(status, current_user, amount=amount)

    await db.commit()
    return {"message": f"Transfer offer {status.value}"}

class ContractUpdateModel(BaseModel):
    salary: Optional[float] = None
    duration_months: Optional[int] = None
    buyout_clause: Optional[float] = None

@router.put("/offer/contract/{offer_id}")
async def update_contract_offer(
    offer_id: int,
    status: ContractState,
    update_data: ContractUpdateModel,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not current_user.pro_profile and not current_user.owner_profile:
        raise HTTPException(status_code=403, detail="You must be a pro or an owner to update contracts")

    offer_result = await db.execute(
        select(Contract).options(selectinload(Contract.team)).where(Contract.id == offer_id)
    )
    offer = offer_result.scalars().first()

    if not offer:
        raise HTTPException(status_code=404, detail="Contract not found")

    is_my_pro_contract = current_user.pro_profile and offer.pro_id == current_user.pro_profile.id
    is_my_team_contract = current_user.owner_profile and offer.team and offer.team.owner_id == current_user.owner_profile.id

    if not is_my_pro_contract and not is_my_team_contract:
        raise HTTPException(status_code=403, detail="Not your contract")

    user_perms = [p.name for p in current_user.all_permissions]
    has_admin = any(r.name == "Admin" for r in current_user.roles)

    if is_my_pro_contract and not has_admin:
        if "accept_contracts" not in user_perms:
            raise HTTPException(status_code=403, detail="You lack the 'accept_contracts' permission.")
            
    if is_my_team_contract and not has_admin:
        if "send_contracts" not in user_perms:
            raise HTTPException(status_code=403, detail="You lack the 'send_contracts' permission.")

    from app.services.states.context import ContractContext
    context = ContractContext(offer, db)
    await context.transition_to(
        status, 
        current_user, 
        salary=update_data.salary, 
        duration_months=update_data.duration_months, 
        buyout_clause=update_data.buyout_clause
    )

    await db.commit()
    return {"message": f"Contract offer {status.value}"}
