"""
Trazabilidad de elementos críticos: informa a PostgreSQL qué usuario de la aplicación
hace cada cambio.

Los triggers de contracts y transfer_offers (migración b9d3f5a1c7e4) leen las variables
de sesión app.user_id y app.user_email. set_config(..., true) las deja vivas solo hasta el
fin de la transacción, así que se vuelven a fijar al comienzo de cada transacción de la
sesión (evento after_begin) mientras la sesión tenga un usuario asociado.
"""
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

AUDIT_USER_KEY = "audit_user"

_SET_USER = text(
    "SELECT set_config('app.user_id', :user_id, true), set_config('app.user_email', :email, true)"
)


def _params(user_id: int, email: str) -> dict:
    return {"user_id": str(user_id), "email": email}


@event.listens_for(Session, "after_begin")
def _apply_audit_user(session: Session, transaction, connection) -> None:
    user = session.info.get(AUDIT_USER_KEY)
    if user:
        connection.execute(_SET_USER, _params(*user))


async def bind_audit_user(db: AsyncSession, user_id: int, email: str) -> None:
    """Asocia el usuario autenticado a la sesión de base para que los triggers lo registren."""
    db.info[AUDIT_USER_KEY] = (user_id, email)
    if db.in_transaction():
        # La transacción ya empezó (la consulta que cargó al usuario): se fija ahora.
        await db.execute(_SET_USER, _params(user_id, email))


# --- Lectura de la trazabilidad -------------------------------------------------------

TRACKED_TABLES = ("contracts", "transfer_offers")

# Orden en que se muestran los campos (el resto va al final, alfabético)
_FIELD_ORDER = [
    "status", "salary", "duration_months", "buyout_clause", "start_date", "end_date",
    "amount", "proposed_salary", "proposed_duration_months", "proposed_buyout_clause",
    "team_id", "from_team_id", "to_team_id", "pro_id", "transfer_offer_id",
    "is_renegotiation", "is_deleted",
]


def _field_key(name: str):
    return (_FIELD_ORDER.index(name), "") if name in _FIELD_ORDER else (len(_FIELD_ORDER), name)


def action_label(operation: str, old_data: dict | None, new_data: dict | None) -> str:
    """Nombre de la acción para el reporte. La baja lógica (is_deleted false -> true) es un UPDATE."""
    if operation == "SNAPSHOT":
        return "Estado inicial"
    if operation == "INSERT":
        return "Alta"
    if operation == "DELETE":
        return "Eliminación definitiva"
    if not (old_data or {}).get("is_deleted") and (new_data or {}).get("is_deleted"):
        return "Baja lógica"
    if (old_data or {}).get("is_deleted") and not (new_data or {}).get("is_deleted"):
        return "Recuperación"
    return "Modificación"


def field_changes(operation: str, old_data: dict | None, new_data: dict | None,
                  changed_fields: list[str] | None) -> list[dict]:
    """
    Lista {field, old, new} con lo que registró, modificó o eliminó la operación:
    en un alta o en el estado inicial (SNAPSHOT) todos los valores, en una eliminación todos los originales y en
    una modificación solo los campos que cambiaron.
    """
    old_data, new_data = old_data or {}, new_data or {}
    if operation == "UPDATE":
        fields = changed_fields or [k for k in new_data if new_data.get(k) != old_data.get(k)]
    else:
        fields = list((old_data if operation == "DELETE" else new_data).keys())
    fields = sorted((f for f in fields if f != "id"), key=_field_key)
    return [
        {"field": f,
         "old": old_data.get(f) if operation in ("UPDATE", "DELETE") else None,
         "new": new_data.get(f) if operation != "DELETE" else None}
        for f in fields
    ]
