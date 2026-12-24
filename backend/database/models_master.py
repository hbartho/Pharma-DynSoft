"""
Modèles Master (schéma public) - Gestion des pharmacies (tenants) et annuaire global des utilisateurs.
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, Text, JSON, DateTime, Float, Date, Integer
from sqlalchemy.dialects.postgresql import UUID
from database.base import Base, UUIDMixin, TimestampMixin


class Tenant(Base, UUIDMixin, TimestampMixin):
    """Modèle pour les tenants (pharmacies ou boutiques) dans la base master."""
    
    __tablename__ = "tenants"
    __table_args__ = {"schema": "public", "extend_existing": True}
    
    # Identifiant unique du tenant (utilisé pour le nom du schéma)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    
    # Informations du commerce
    name = Column(String(255), nullable=False)
    address = Column(Text, nullable=True)
    phone = Column(String(50), nullable=True)
    email = Column(String(255), nullable=True)
    
    # Type de commerce : 'pharmacy' (défaut) ou 'shop' (boutique générique)
    business_type = Column(String(20), default="pharmacy", nullable=False)
    
    # Configuration
    is_active = Column(Boolean, default=True, nullable=False)
    settings = Column(JSON, default=dict, nullable=False)
    
    # Nom du schéma / base de données
    database_name = Column(String(255), nullable=False)
    
    def __repr__(self):
        return f"<Tenant(slug='{self.slug}', name='{self.name}', type='{self.business_type}')>"


class UserDirectory(Base, UUIDMixin, TimestampMixin):
    """Annuaire global email -> pharmacie (et comptes super admin plateforme)."""
    
    __tablename__ = "user_directory"
    __table_args__ = {"schema": "public", "extend_existing": True}
    
    email = Column(String(255), unique=True, nullable=False, index=True)
    tenant_slug = Column(String(100), nullable=True, index=True)
    is_super_admin = Column(Boolean, default=False, nullable=False)
    password_hash = Column(String(255), nullable=True)  # uniquement pour les super admins
    name = Column(String(255), nullable=True)
    
    def __repr__(self):
        return f"<UserDirectory(email='{self.email}', tenant='{self.tenant_slug}', super_admin={self.is_super_admin})>"


class SyncState(Base, UUIDMixin, TimestampMixin):
    """État de la synchronisation cloud d'une pharmacie (côté local = émetteur, côté cloud = récepteur)."""
    
    __tablename__ = "sync_state"
    __table_args__ = {"schema": "public", "extend_existing": True}
    
    slug = Column(String(100), unique=True, nullable=False, index=True)
    cursor = Column(DateTime(timezone=True), nullable=True)          # dernières modifs envoyées (incrémental)
    last_full_at = Column(DateTime(timezone=True), nullable=True)
    last_success_at = Column(DateTime(timezone=True), nullable=True)
    last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    last_stats = Column(JSON, default=dict, nullable=False)
    needs_full = Column(Boolean, default=False, nullable=False)
    active_session_id = Column(String(64), nullable=True)            # côté cloud : session de réception en cours
    active_full = Column(Boolean, default=False, nullable=False)
    last_poll_at = Column(DateTime(timezone=True), nullable=True)    # côté cloud : dernière interrogation du serveur local


class RemoteCommand(Base, UUIDMixin, TimestampMixin):
    """Action faite par l'admin sur le cloud, à exécuter par le serveur local du commerce."""

    __tablename__ = "remote_commands"
    __table_args__ = {"schema": "public", "extend_existing": True}

    tenant_slug = Column(String(100), nullable=False, index=True)
    method = Column(String(10), nullable=False)
    path = Column(String(500), nullable=False)
    query = Column(Text, default="", nullable=False)
    body = Column(Text, default="", nullable=False)
    content_type = Column(String(200), default="", nullable=False)
    user = Column(JSON, default=dict, nullable=False)
    status = Column(String(20), default="pending", nullable=False, index=True)   # pending | running | done | failed
    claimed_at = Column(DateTime(timezone=True), nullable=True)
    executed_at = Column(DateTime(timezone=True), nullable=True)
    synced_at = Column(DateTime(timezone=True), nullable=True)
    response_status = Column(Integer, nullable=True)
    response_body = Column(Text, nullable=True)


class LocalSetting(Base):
    """Paramètres d'installation d'un serveur local (remplacent le .env après la première installation)."""

    __tablename__ = "local_settings"

    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=True)


class TwoFactorChallenge(Base):
    """Défi OTP en cours (partagé entre les workers du serveur)."""

    __tablename__ = "two_factor_challenges"

    id = Column(String(64), primary_key=True)
    digest = Column(String(64), nullable=False)
    payload = Column(JSON, default=dict, nullable=False)
    phone = Column(String(30), nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    sent_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class RevokedSession(Base):
    """Sessions fermées avant l'expiration du jeton (déconnexion, mot de passe réinitialisé)."""

    __tablename__ = "revoked_sessions"

    key = Column(String(200), primary_key=True)   # s:<session_id> ou u:<commerce>:<utilisateur>
    revoked_at = Column(DateTime(timezone=True), nullable=False)


class LoginFailure(Base):
    """Échecs de connexion récents par couple IP + email (verrouillage partagé entre workers)."""

    __tablename__ = "login_failures"

    key = Column(String(300), primary_key=True)
    count = Column(Integer, default=0, nullable=False)
    first_at = Column(DateTime(timezone=True), nullable=False)
    last_at = Column(DateTime(timezone=True), nullable=False)


class SubscriptionPayment(Base):
    """Mensualité réglée par une pharmacie (abonnement DynSoft)."""

    __tablename__ = "subscription_payments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_slug = Column(String(100), nullable=False, index=True)
    period = Column(String(7), nullable=False)  # AAAA-MM
    amount = Column(Float, nullable=False)
    method = Column(String(30), nullable=True)
    reference = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    paid_at = Column(Date, nullable=False)
    recorded_by = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
