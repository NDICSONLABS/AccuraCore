from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from accura.modules.identity.public import (
    SoDViolation,
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import build_organization_use_cases


def _setup(session: Session) -> tuple[str, str, str]:
    identity = build_identity_use_cases(session)
    org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
    owner = identity.manage_users.create("o@example.com", "O", "owner-password-123")
    entity = org.manage_entities.create(
        org.manage_organization.create("Org", owner.id).id,
        "Entity",
        "CM",
        "SYCEBNL",
        "XAF",
        "Africa/Douala",
        1,
        1,
    )
    return owner.id, entity.org_id, entity.id


def test_entity_scoped_role_does_not_grant_org_wide(session: Session) -> None:
    _, org_id, entity_id = _setup(session)
    identity = build_identity_use_cases(session)
    org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
    viewer = identity.manage_users.create("v@example.com", "V", "viewer-password-123")
    org.manage_access.add_member(org_id, viewer.id, "viewer", entity_id)
    assert "accounting.view" in org.manage_access.resolve_permissions(viewer.id, org_id, entity_id)
    assert org.manage_access.resolve_permissions(viewer.id, org_id, None) == frozenset()


def test_sod_rule_blocks_second_role(session: Session) -> None:
    _, org_id, _ = _setup(session)
    identity = build_identity_use_cases(session)
    org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
    user = identity.manage_users.create("c@example.com", "C", "checker-password-123")
    org.manage_access.add_sod_rule(org_id, "accounting.create", "accounting.approve")
    org.manage_access.create_role(org_id, "maker", ["accounting.create"])
    org.manage_access.create_role(org_id, "checker", ["accounting.approve"])
    org.manage_access.add_member(org_id, user.id, "maker", None)
    with pytest.raises(SoDViolation):
        org.manage_access.add_member(org_id, user.id, "checker", None)
