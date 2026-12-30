"""Un pharmacien ou un caissier ne travaille que caisse ouverte ; la planification dit s'il peut l'ouvrir."""
import uuid
from typing import Optional


def schedule_status(user_id: str) -> dict:
    """Situation par rapport à l'horaire du jour : {eligible, reason, schedule, current_time} (heure du commerce)."""
    from database.config import db_manager
    from database.models_tenant import ShiftSchedule
    from database.tenant_context import get_current_tenant
    from services.tz_service import now_local
    now = now_local()
    today, current_time = now.date(), now.strftime('%H:%M')
    with db_manager.get_tenant_session(get_current_tenant()) as session:
        row = session.query(ShiftSchedule).filter(
            ShiftSchedule.user_id == uuid.UUID(user_id), ShiftSchedule.schedule_date == today).first()
        schedule = row and {
            "id": str(row.id), "user_id": str(row.user_id), "user_code": row.user_code, "user_name": row.user_name, "role": row.role,
            "scheduled_date": row.schedule_date.isoformat(), "start_time": row.start_time, "end_time": row.end_time,
            "max_duration_hours": row.max_duration_hours, "notes": row.notes, "is_active": True,
            "created_at": row.created_at, "tenant_id": get_current_tenant()}
    reason = None
    if not schedule:
        reason = f"Vous n'êtes pas planifié pour travailler aujourd'hui ({today}). Contactez votre administrateur."
    elif current_time < (schedule["start_time"] or '00:00'):
        reason = f"Votre shift commence à {schedule['start_time']}. Il est actuellement {current_time}"
    elif current_time > (schedule["end_time"] or '23:59'):
        reason = f"Votre shift s'est terminé à {schedule['end_time']}. Il est actuellement {current_time}"
    return {"eligible": reason is None, "reason": reason, "schedule": schedule or None, "current_time": current_time}


def off_duty_reason(user_id: str) -> Optional[str]:
    """Motif du refus si la personne n'a pas de caisse ouverte, même planifiée ; sinon None. Même règle que l'écran (frontend/src/components/Layout.js)."""
    from database.repositories_extended import ShiftRepository
    if ShiftRepository().get_active_by_user_str(user_id):
        return None
    return schedule_status(user_id)["reason"] or "Ouvrez votre caisse pour continuer."
