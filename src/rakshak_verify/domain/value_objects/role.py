"""Role value object — RBAC roles for merchant tenant users.

Roles define what actions a user may perform within their merchant tenant.
"""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    """Merchant tenant user roles.

    Merchant:      Can create and view verifications for their own merchant.
    Merchant Owner: Can manage merchant settings and other users.
    Support Agent: Can view verifications and evidence for their merchant.
    Risk Analyst:  Can view verifications and evidence, flag suspicious state.
    Administrator: Full access across all merchants (platform-level).
    """

    MERCHANT = "merchant"
    MERCHANT_OWNER = "merchant_owner"
    SUPPORT_AGENT = "support_agent"
    RISK_ANALYST = "risk_analyst"
    ADMINISTRATOR = "administrator"
