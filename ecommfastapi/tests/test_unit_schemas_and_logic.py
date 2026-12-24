"""Unit tests for Pydantic schemas, upload validation, JWT/DB utilities, embeddings, and state helpers."""

import io
import math

import pytest
from fastapi import HTTPException, UploadFile
from pydantic import ValidationError

from app.account.schemas import UserCreate
from app.account.utils import (
    create_access_token,
    create_email_verification_token,
    decode_token,
    verify_email_token_and_get_user_id,
)
from app.ai.config import estimate_cost_usd
from app.ai.llm import _l2_normalize
from app.ai.tools import ExecutionState
from app.cart.schemas import CartItemCreate
from app.db.config import normalize_async_db_url
from app.payment.schemas import PaymentCreate
from app.product.schemas import ProductUpdate
from app.product.utils import MAX_UPLOAD_BYTES, save_upload_file


def test_user_create_blocks_mass_assignment_and_weak_passwords():
    # is_admin / is_verified must not be fields on UserCreate
    assert "is_admin" not in UserCreate.model_fields
    assert "is_verified" not in UserCreate.model_fields

    with pytest.raises(ValidationError):
        UserCreate(email="test@example.com", password="short")
    with pytest.raises(ValidationError):
        UserCreate(email="test@example.com", password="alllowercase123")
    with pytest.raises(ValidationError):
        UserCreate(email="test@example.com", password="NoDigitsHere")

    valid = UserCreate(email="test@example.com", password="StrongPass123")
    assert valid.email == "test@example.com"


def test_cart_payment_product_schema_bounds():
    with pytest.raises(ValidationError):
        CartItemCreate(product_id=1, quantity=0)
    with pytest.raises(ValidationError):
        CartItemCreate(product_id=1, quantity=-3)
    with pytest.raises(ValidationError):
        CartItemCreate(product_id=1, quantity=50)
    with pytest.raises(ValidationError):
        CartItemCreate(product_id=0, quantity=1)
    assert CartItemCreate(product_id=1, quantity=2).quantity == 2

    with pytest.raises(ValidationError):
        PaymentCreate(amount=0, shipping_address_id=1)
    with pytest.raises(ValidationError):
        PaymentCreate(amount=-100, shipping_address_id=1)

    with pytest.raises(ValidationError):
        ProductUpdate(price=-5.0)
    with pytest.raises(ValidationError):
        ProductUpdate(stock_quantity=-1)
    assert ProductUpdate(price=10.0, stock_quantity=0).stock_quantity == 0


def test_normalize_async_db_url_neon_pooler():
    raw = "postgresql://u:p@ep-test-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    clean, args = normalize_async_db_url(raw)
    assert clean.startswith("postgresql+asyncpg://")
    assert "sslmode" not in clean
    assert "channel_binding" not in clean
    assert "ssl" in args
    assert args["statement_cache_size"] == 0
    assert args["prepared_statement_cache_size"] == 0


def test_jwt_validation_edge_cases():
    tok = create_access_token({"sub": "42"})
    assert decode_token(tok)["sub"] == "42"

    vtok = create_email_verification_token(7)
    assert verify_email_token_and_get_user_id(vtok, "verify_email") == 7
    assert verify_email_token_and_get_user_id(vtok, "password_reset") is None

    bad_sub = create_access_token({"sub": "not-an-int", "type": "verify_email"})
    assert verify_email_token_and_get_user_id(bad_sub, "verify_email") is None

    with pytest.raises(HTTPException) as exc:
        decode_token("not.a.jwt")
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_upload_validation_blocks_dangerous_files_and_oversize():
    bad_ext = UploadFile(filename="shell.php", file=io.BytesIO(b"<?php echo 1; ?>"))
    with pytest.raises(HTTPException) as exc:
        await save_upload_file(bad_ext, "images")
    assert exc.value.status_code == 400

    svg = UploadFile(filename="xss.svg", file=io.BytesIO(b"<svg onload=alert(1)></svg>"))
    with pytest.raises(HTTPException) as exc:
        await save_upload_file(svg, "images")
    assert exc.value.status_code == 400

    traversal = UploadFile(filename="pic.png", file=io.BytesIO(b"\x89PNG"))
    with pytest.raises(HTTPException) as exc:
        await save_upload_file(traversal, "../escape")
    assert exc.value.status_code == 400

    big = UploadFile(filename="big.jpg", file=io.BytesIO(b"a" * (MAX_UPLOAD_BYTES + 10)))
    with pytest.raises(HTTPException) as exc:
        await save_upload_file(big, "images")
    assert exc.value.status_code == 413


def test_l2_normalize_and_cost_estimator():
    v = _l2_normalize([3.0, 4.0])
    assert math.isclose(v[0], 0.6, rel_tol=1e-6)
    assert math.isclose(v[1], 0.8, rel_tol=1e-6)
    assert _l2_normalize([0.0, 0.0]) == [0.0, 0.0]

    assert estimate_cost_usd("gemini-3.5-flash-lite", 1_000_000, 1_000_000) == 0.5
    assert estimate_cost_usd("unknown-model", -10, -5) == 0.0


def test_execution_state_cards_suppression():
    st = ExecutionState()
    st.register_product({"id": 1, "title": "Item 1", "slug": "item-1", "price": 1000, "description": "d"})
    assert len(st.cards_payload()["products"]) == 1

    # Suppressed when cart updated
    st.cart_updated = True
    assert st.cards_payload()["products"] == []
    st.cart_updated = False

    # Suppressed when bundle present
    st.bundle = {"items": []}
    assert st.cards_payload()["products"] == []
    st.bundle = None

    # Suppressed when orders present
    st.orders = [{"id": 1}]
    assert st.cards_payload()["products"] == []
    st.orders = []

    # Suppressed when comparison has >=2 items
    st.comparison = [{"id": 1}, {"id": 2}]
    assert st.cards_payload()["products"] == []
