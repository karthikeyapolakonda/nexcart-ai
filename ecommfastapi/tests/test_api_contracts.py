"""API contract, auth, RBAC, IDOR, validation, rate-limit, and error-handling tests (isolated ASGITransport)."""

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.account.deps import get_current_user, get_optional_user
from app.account.models import User
from app.ai.guardrails import SlidingWindowRateLimiter
from app.ai.models import AIConversation, AIMessage
from app.ai import routers as ai_routers
from app.db.config import get_session
from app.main import app


def _make_user(uid: int, email: str, is_admin: bool = False) -> User:
    return User(id=uid, email=email, hashed_password="x", is_active=True, is_admin=is_admin, is_verified=True)


@pytest.fixture
def client_factory():
    """Creates an AsyncClient with overridden DB/auth deps; always clears overrides afterward."""
    async def _make(session_override=None, user=None, optional_user=None):
        async def _fake_session():
            yield session_override or AsyncMock()

        app.dependency_overrides[get_session] = _fake_session
        if user is not None:
            app.dependency_overrides[get_current_user] = lambda: user
        if optional_user is not None:
            app.dependency_overrides[get_optional_user] = lambda: optional_user
        else:
            app.dependency_overrides[get_optional_user] = lambda: None
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    yield _make
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_security_headers_and_health_degraded_returns_503(client_factory):
    # Force DB failure inside /health
    mock_cm = AsyncMock()
    mock_cm.__aenter__.side_effect = RuntimeError("db down")
    with patch("app.main.async_session", return_value=mock_cm):
        async with await client_factory() as client:
            r = await client.get("/health")
            assert r.status_code == 503
            body = r.json()
            assert body["status"] == "degraded"
            assert body["database"] == "unreachable"
            assert "model" not in body
            assert r.headers["x-content-type-options"] == "nosniff"
            assert r.headers["x-frame-options"] == "DENY"


@pytest.mark.asyncio
async def test_unauthenticated_access_blocked_on_protected_routes(client_factory):
    async with await client_factory() as client:
        for method, path in [
            ("GET", "/api/account/me"),
            ("GET", "/api/carts"),
            ("GET", "/api/orders"),
            ("GET", "/api/payments"),
            ("GET", "/api/shippings/addresses"),
            ("GET", "/api/ai/analytics/overview"),
            ("GET", "/api/ai/evals"),
            ("POST", "/api/ai/reindex"),
            ("POST", "/api/ai/evals/run"),
        ]:
            resp = await client.request(method, path)
            assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"


@pytest.mark.asyncio
async def test_customer_cannot_access_admin_endpoints(client_factory):
    cust = _make_user(2, "cust@nexcart.ai", is_admin=False)
    async with await client_factory(user=cust, optional_user=cust) as client:
        for method, path in [
            ("GET", "/api/account/admin"),
            ("GET", "/api/orders/admin/all"),
            ("GET", "/api/ai/analytics/overview"),
            ("GET", "/api/ai/evals"),
            ("POST", "/api/ai/reindex"),
            ("POST", "/api/ai/evals/run"),
        ]:
            resp = await client.request(method, path)
            assert resp.status_code == 403, f"{method} {path} returned {resp.status_code}"


@pytest.mark.asyncio
async def test_feedback_idor_blocked_for_other_authenticated_user(client_factory):
    attacker = _make_user(99, "attacker@nexcart.ai", is_admin=False)
    msg_id = uuid.uuid4()
    conv_id = uuid.uuid4()
    victim_msg = AIMessage(id=msg_id, conversation_id=conv_id, role="assistant", content="Hi")
    victim_conv = AIConversation(id=conv_id, user_id=2, title="Private")

    fake_session = AsyncMock()
    async def _get(model, ident):
        if model is AIMessage and ident == msg_id:
            return victim_msg
        if model is AIConversation and ident == conv_id:
            return victim_conv
        return None
    fake_session.get.side_effect = _get

    async with await client_factory(session_override=fake_session, user=attacker, optional_user=attacker) as client:
        resp = await client.post(f"/api/ai/messages/{msg_id}/feedback", json={"rating": -1, "note": "spam"})
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_conversation_idor_blocked_for_other_user_and_wrong_guest(client_factory):
    other = _make_user(77, "other@nexcart.ai", is_admin=False)
    conv_id = uuid.uuid4()
    victim_conv = AIConversation(
        id=conv_id, user_id=2, title="Private",
        created_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc),
    )
    fake_session = AsyncMock()
    fake_session.get.return_value = victim_conv

    async with await client_factory(session_override=fake_session, user=other, optional_user=other) as client:
        assert (await client.get(f"/api/ai/conversations/{conv_id}")).status_code == 403
        assert (await client.delete(f"/api/ai/conversations/{conv_id}")).status_code == 403


@pytest.mark.asyncio
async def test_validation_errors_on_bad_inputs(client_factory):
    async with await client_factory() as client:
        # Invalid UUID path
        assert (await client.get("/api/ai/conversations/not-a-uuid")).status_code == 422
        # Invalid mode
        assert (await client.get("/api/ai/search?q=watch&mode=bogus")).status_code == 422
        # Negative min_price
        assert (await client.get("/api/ai/search?q=watch&min_price=-5")).status_code == 422
        # min_price > max_price
        assert (await client.get("/api/ai/search?q=watch&min_price=5000&max_price=1000")).status_code == 400
        # Oversized chat message (>2000 chars)
        assert (await client.post("/api/ai/chat", json={"message": "x" * 2500})).status_code == 422
        # Empty chat message
        assert (await client.post("/api/ai/chat", json={"message": ""})).status_code == 422
        # Invalid JSON
        r = await client.post("/api/ai/chat", content="{bad json", headers={"Content-Type": "application/json"})
        assert r.status_code == 422
        # Invalid product search negative price
        assert (await client.get("/api/products/search?min_price=-10")).status_code == 422


@pytest.mark.asyncio
async def test_rate_limit_cannot_be_bypassed_by_rotating_guest_id(client_factory):
    old_limiter = ai_routers.rate_limiter
    ai_routers.rate_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    try:
        fake_reply = {
            "conversation_id": uuid.uuid4(),
            "message_id": uuid.uuid4(),
            "trace_id": uuid.uuid4(),
            "intent": "general",
            "reply": "ok",
            "citations": [],
            "tool_calls": [],
            "cards": {},
            "latency_ms": 5,
            "ttft_ms": 5,
            "prompt_tokens": 0,
            "output_tokens": 0,
            "estimated_cost_usd": 0.0,
            "model_used": "direct-reply",
            "fallback_triggered": False,
            "guardrail_triggered": False,
            "grounding_score": 1.0,
            "cart_updated": False,
            "suggested_followups": [],
        }
        with patch("app.ai.routers.run_chat_turn", new=AsyncMock(return_value=fake_reply)):
            async with await client_factory() as client:
                r1 = await client.post("/api/ai/chat", json={"message": "hi", "guest_session_id": "guest-a"})
                r2 = await client.post("/api/ai/chat", json={"message": "hi", "guest_session_id": "guest-b"})
                r3 = await client.post("/api/ai/chat", json={"message": "hi", "guest_session_id": "guest-c"})
                assert r1.status_code == 200
                assert r2.status_code == 200
                assert r3.status_code == 429
                assert "retry-after" in r3.headers
    finally:
        ai_routers.rate_limiter = old_limiter


@pytest.mark.asyncio
async def test_register_ignores_admin_escalation_and_rejects_weak_password(client_factory):
    fake_session = AsyncMock()
    async with await client_factory(session_override=fake_session) as client:
        r_weak = await client.post("/api/account/register", json={"email": "a@example.com", "password": "weak"})
        assert r_weak.status_code == 422

        # Register ignores extra is_admin field; create_user receives only email & password
        res_mock = MagicMock()
        res_mock.first.return_value = None
        fake_session.scalars.return_value = res_mock
        fake_session.add = MagicMock()
        async def _refresh(obj):
            obj.id = 123
            obj.is_active = True
            obj.is_admin = False
            obj.is_verified = False
        fake_session.refresh.side_effect = _refresh
        r_ok = await client.post(
            "/api/account/register",
            json={"email": "new@example.com", "password": "StrongPass123", "is_admin": True, "is_verified": True},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["is_admin"] is False
        assert r_ok.json()["is_verified"] is False


@pytest.mark.asyncio
async def test_demo_login_sets_httponly_cookies_for_non_admin_user(client_factory):
    from app.account import routers as acc_routers

    old_limiter = acc_routers._demo_rate_limiter
    acc_routers._demo_rate_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)
    try:
        fake_session = AsyncMock()
        demo = _make_user(2, "demo@nexcart.ai", is_admin=False)
        res_mock = MagicMock()
        res_mock.first.return_value = demo
        fake_session.scalars.return_value = res_mock

        with patch("app.account.routers.create_tokens", new=AsyncMock(return_value={"access_token": "tok_a", "refresh_token": "tok_r"})):
            async with await client_factory(session_override=fake_session) as client:
                r = await client.post("/api/account/demo-login")
                assert r.status_code == 200
                body = r.json()
                assert body["user"]["email"] == "demo@nexcart.ai"
                assert body["user"]["is_admin"] is False
                set_cookies = " | ".join(r.headers.get_list("set-cookie"))
                assert "access_token=tok_a" in set_cookies
                assert "refresh_token=tok_r" in set_cookies
                assert "httponly" in set_cookies.lower()
    finally:
        acc_routers._demo_rate_limiter = old_limiter


@pytest.mark.asyncio
async def test_demo_login_blocks_admin_and_disabled_and_rate_limits(client_factory):
    from app.account import routers as acc_routers

    old_limiter = acc_routers._demo_rate_limiter
    acc_routers._demo_rate_limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
    try:
        fake_session = AsyncMock()
        admin = _make_user(1, "demo@nexcart.ai", is_admin=True)
        res_mock = MagicMock()
        res_mock.first.return_value = admin
        fake_session.scalars.return_value = res_mock

        async with await client_factory(session_override=fake_session) as client:
            # First call hits admin guard (never issues cookies for an admin account)
            r_admin = await client.post("/api/account/demo-login")
            assert r_admin.status_code == 403
            assert not r_admin.headers.get_list("set-cookie")

            # Second call hits IP rate limiter
            r_429 = await client.post("/api/account/demo-login")
            assert r_429.status_code == 429
            assert "retry-after" in r_429.headers

        with patch.object(acc_routers, "DEMO_LOGIN_ENABLED", False):
            async with await client_factory(session_override=fake_session) as client:
                r_off = await client.post("/api/account/demo-login")
                assert r_off.status_code == 403
    finally:
        acc_routers._demo_rate_limiter = old_limiter


@pytest.mark.asyncio
async def test_demo_account_cannot_change_password(client_factory):
    demo = _make_user(2, "demo@nexcart.ai", is_admin=False)
    async with await client_factory(user=demo) as client:
        r = await client.post(
            "/api/account/change-password",
            json={"old_password": "OldPassword1", "new_password": "NewPassword2"},
        )
        assert r.status_code == 403
