"""DistriMind Streamlit frontend.

This app is a pure API client: every workflow (auth, chat, approvals, business
data) is executed by the FastAPI backend. It never re-implements business rules.
"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import streamlit as st

from api_client import APIClient, APIError, SessionExpired, Tokens

st.set_page_config(
    page_title="DistriMind",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)

ROLE_AGENTS: dict[str, list[str]] = {
    "manager": ["forecasting", "inventory", "routing", "pricing", "retailer"],
    "sales_rep": ["forecasting", "inventory", "routing", "retailer"],
    "retailer": ["retailer"],
}

ROLE_LABELS = {
    "manager": "Manager",
    "sales_rep": "Sales Representative",
    "retailer": "Retailer",
}


# --------------------------------------------------------------------------- state
def get_client() -> APIClient:
    client = st.session_state.get("api_client")
    if client is None:
        client = APIClient()
        st.session_state["api_client"] = client
    return client


def set_tokens(client: APIClient, tokens: Tokens) -> None:
    client.apply_tokens(tokens)
    st.session_state["user"] = tokens.user


def sign_out() -> None:
    client = get_client()
    client.logout()
    st.session_state.pop("user", None)
    st.session_state.pop("page", None)
    st.rerun()


def current_user() -> dict[str, Any] | None:
    user = st.session_state.get("user")
    if user:
        return user
    client = get_client()
    if client.authenticated:
        try:
            user = client.me()
            st.session_state["user"] = user
            return user
        except SessionExpired:
            client.clear()
        except APIError:
            client.clear()
    return None


# --------------------------------------------------------------------------- format
def money(value: Any) -> str:
    try:
        return f"SAR {float(value):,.2f}"
    except (TypeError, ValueError):
        return "SAR 0.00"


def number(value: Any) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "0"


def status_badge(status: str) -> str:
    colours = {
        "pending": "🟡",
        "approved": "🔵",
        "executing": "🟣",
        "executed": "🟢",
        "rejected": "🔴",
        "expired": "⚪",
        "failed": "🔴",
        "completed": "🟢",
        "awaiting_approval": "🟡",
    }
    return f"{colours.get(status, '⚪')} {status.replace('_', ' ').title()}"


def render_error(exc: Exception) -> None:
    if isinstance(exc, APIError):
        detail_text = ""
        if exc.details and not isinstance(exc.details, (list, str)):
            # list details are already folded into message
            detail_text = f"\n\nDetails: `{exc.details}`"
        st.error(f"{exc.message}" + (f"\n\n`{exc.code}`" if exc.code else "") + detail_text)
    else:  # pragma: no cover - defensive
        st.error(str(exc))


# --------------------------------------------------------------------------- auth
def page_login() -> None:
    client = get_client()
    st.title("📦 DistriMind")
    st.caption("Multi-agent retail & distribution management platform")

    left, right = st.columns([1, 1], gap="large")
    with left:
        st.subheader("Sign in")
        with st.form("login_form"):
            email = st.text_input("Work email", placeholder="manager@distrimind.com")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", use_container_width=True, type="primary")
        if submitted:
            try:
                tokens = client.login(email.strip(), password)
                set_tokens(client, tokens)
                st.rerun()
            except APIError as exc:
                render_error(exc)
        st.caption(
            "Demo accounts (after seeding): manager@distrimind.com / ManagerDemo123!, "
            "rep@distrimind.com / RepDemo123!, retailer@distrimind.com / RetailerDemo123!"
        )

    with right:
        st.subheader("Create a retailer account")
        st.caption("Public registration only creates retailer accounts. Ask a manager for staff access.")
        with st.form("signup_form"):
            full_name = st.text_input("Full name", key="signup_name")
            signup_email = st.text_input("Email", key="signup_email")
            retailer_name = st.text_input("Business name", key="signup_retailer")
            city = st.text_input("City", value="Riyadh", key="signup_city")
            phone = st.text_input("Phone", key="signup_phone")
            address = st.text_area("Address", key="signup_address")
            signup_password = st.text_input("Password", type="password", key="signup_password")
            created = st.form_submit_button("Create account", use_container_width=True)
        if created:
            try:
                tokens = client.signup(
                    {
                        "email": signup_email.strip(),
                        "password": signup_password,
                        "full_name": full_name.strip(),
                        "retailer_name": retailer_name.strip() or None,
                        "city": city.strip() or "Riyadh",
                        "phone": phone.strip() or None,
                        "address": address.strip() or None,
                    }
                )
                set_tokens(client, tokens)
                st.rerun()
            except APIError as exc:
                render_error(exc)


# --------------------------------------------------------------------------- dashboard
def page_dashboard(client: APIClient, user: dict[str, Any]) -> None:
    st.header("Dashboard")
    data = client.get("/analytics/dashboard")
    overview = data.get("overview", {})

    cols = st.columns(4)
    cols[0].metric(
        "Revenue (30d)",
        money(overview.get("revenue_30d")),
        f"{overview.get('revenue_change_pct', 0):+.1f}% vs previous",
    )
    cols[1].metric("Orders (30d)", number(overview.get("orders_30d")))
    cols[2].metric("Units sold (30d)", number(overview.get("units_30d")))
    cols[3].metric("Active retailers (30d)", number(overview.get("active_retailers_30d")))

    if user.get("role") == "manager":
        cols = st.columns(3)
        cols[0].metric("Low-stock positions", number(overview.get("low_stock_positions")))
        cols[1].metric("Pending approvals", number(overview.get("pending_approvals")))
        cols[2].metric("Active agent runs", number(overview.get("active_executions")))

    st.divider()
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Revenue trend")
        trend = pd.DataFrame(data.get("revenue_trend", []))
        if not trend.empty:
            st.line_chart(trend, x="month", y="revenue", height=280)
        else:
            st.info("No sales history is available yet.")
    with right:
        st.subheader("Category mix (30d)")
        mix = pd.DataFrame(data.get("category_mix", []))
        if not mix.empty:
            label = "category" if "category" in mix.columns else mix.columns[0]
            st.bar_chart(mix, x=label, y="revenue", height=280)
        else:
            st.info("No category sales data yet.")

    left, right = st.columns([1, 1])
    with left:
        st.subheader("Top products (30d)")
        top = pd.DataFrame(data.get("top_products", []))
        if not top.empty:
            names = "name" if "name" in top.columns else top.columns[0]
            st.dataframe(
                top[[names, "revenue", "units"]].rename(
                    columns={names: "Product", "revenue": "Revenue", "units": "Units"}
                ),
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.info("No product sales yet.")
    with right:
        st.subheader("Inventory health")
        health = data.get("inventory_health", {})
        counts = health.get("status_counts", {})
        metric_cols = st.columns(len(counts) or 1)
        for index, (status, count) in enumerate(counts.items()):
            metric_cols[index].metric(status.title(), number(count))
        items = pd.DataFrame(health.get("items", []))
        if not items.empty:
            columns = [c for c in ("sku", "name", "quantity", "status") if c in items.columns]
            st.dataframe(items[columns], hide_index=True, use_container_width=True)

    st.divider()
    left, right = st.columns([1, 2])
    with left:
        st.subheader("Order pipeline")
        orders = data.get("orders", {})
        by_status = orders.get("by_status", {})
        if by_status:
            pipeline = pd.DataFrame(
                [{"status": key.title(), "orders": value} for key, value in by_status.items()]
            )
            st.bar_chart(pipeline, x="status", y="orders", height=240)
        st.metric("Total orders", number(orders.get("total")))
    with right:
        st.subheader("Recent orders")
        recent = pd.DataFrame(data.get("recent_orders", []))
        if not recent.empty:
            st.dataframe(
                recent.rename(
                    columns={
                        "order_number": "Order",
                        "retailer": "Retailer",
                        "status": "Status",
                        "order_date": "Date",
                        "total_amount": "Total",
                    }
                )[["Order", "Retailer", "Status", "Date", "Total"]],
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.info("No orders yet.")


# --------------------------------------------------------------------------- chat
def _load_conversations(client: APIClient) -> list[dict[str, Any]]:
    return client.get("/conversations", limit=100).get("items", [])


def page_chat(client: APIClient, user: dict[str, Any]) -> None:
    st.header("Agent chat")
    conversations = _load_conversations(client)
    role = user.get("role", "retailer")
    agents = ROLE_AGENTS.get(role, ["retailer"])

    with st.expander("➕ New conversation", expanded=not conversations):
        with st.form("new_conversation"):
            title = st.text_input("Title", placeholder="Weekly replenishment review")
            mode_label = st.radio(
                "Mode", ["Auto route", "Direct agent"], horizontal=True, key="new_mode"
            )
            mode = "auto" if mode_label == "Auto route" else "direct"
            selected_agent = None
            if mode == "direct":
                selected_agent = st.selectbox("Agent", agents, key="new_agent")
            created = st.form_submit_button("Create conversation", type="primary")
        if created:
            try:
                client.post(
                    "/conversations",
                    {
                        "title": title.strip() or "New conversation",
                        "mode": mode,
                        "selected_agent": selected_agent,
                    },
                )
                st.rerun()
            except APIError as exc:
                render_error(exc)

    if not conversations:
        st.info("Create a conversation to start working with the agents.")
        return

    titles = {item["id"]: f"{item['title']} ({item.get('message_count', 0)})" for item in conversations}
    selected_id = st.selectbox(
        "Conversation",
        list(titles.keys()),
        format_func=lambda value: titles[value],
        key="active_conversation",
    )
    conversation = next(item for item in conversations if item["id"] == selected_id)

    meta_cols = st.columns([3, 1, 1, 1])
    meta_cols[0].caption(
        f"Mode: **{conversation.get('mode', 'auto')}** · "
        f"Agent: **{conversation.get('selected_agent') or 'auto'}** · "
        f"Messages: {conversation.get('message_count', 0)}"
    )

    detail = client.get(f"/conversations/{selected_id}")
    messages = detail.get("messages", [])

    for message in messages:
        role_name = message.get("role", "assistant")
        with st.chat_message("user" if role_name == "user" else "assistant"):
            if message.get("agent_name"):
                st.caption(f"Agent: {message['agent_name']}")
            st.markdown(message.get("content", ""))
            meta = message.get("meta") or {}
            if meta.get("approval_id"):
                st.warning(f"Approval required · id `{meta['approval_id']}`")

    direct_mode = conversation.get("mode") == "direct"
    body_extra: dict[str, Any] = {"mode": conversation.get("mode", "auto")}
    if direct_mode and conversation.get("selected_agent"):
        body_extra["agent"] = conversation["selected_agent"]

    prompt = st.chat_input("Ask the agents about sales, stock, routes, pricing or policies…")
    if prompt:
        with st.chat_message("user"):
            st.markdown(prompt)
        status = st.status("Routing request…", expanded=True)
        final: dict[str, Any] | None = None
        try:
            for event in client.stream_message(selected_id, {"content": prompt, **body_extra}):
                event_type = event.get("event")
                if event_type == "done":
                    final = event
                    break
                if event_type == "routing":
                    status.write(f"🧭 {event.get('payload', {}).get('reasoning', 'Selecting agents')}")
                elif event_type == "agent_started":
                    status.write(f"🤖 {event.get('agent', 'agent')} started")
                elif event_type == "agent_completed":
                    status.write(f"✅ {event.get('agent', 'agent')} completed")
                elif event_type == "approval_required":
                    status.write("🟡 Approval required before executing the proposed action")
                elif event_type == "error":
                    status.write(f"❌ {event.get('payload', {}).get('message', 'Agent error')}")
            status.update(
                label="Approval required" if (final or {}).get("status") == "awaiting_approval" else "Completed",
                state="complete",
                expanded=False,
            )
        except APIError as exc:
            status.update(label="Request failed", state="error", expanded=True)
            render_error(exc)
        except Exception as exc:  # stream interrupted: fall back to non-streaming call
            status.update(label="Streaming unavailable, retrying…", state="error", expanded=False)
            try:
                client.post(f"/conversations/{selected_id}/messages", {"content": prompt, **body_extra})
            except APIError as fallback_exc:
                render_error(fallback_exc)
            except Exception:
                render_error(exc)
        st.rerun()

    with st.expander("Conversation actions"):
        with st.form("update_conversation"):
            new_title = st.text_input("Rename", value=conversation["title"])
            archived = st.checkbox("Archived", value=conversation.get("is_archived", False))
            saved = st.form_submit_button("Save")
        if saved:
            try:
                client.patch(
                    f"/conversations/{selected_id}",
                    {"title": new_title.strip() or conversation["title"], "is_archived": archived},
                )
                st.rerun()
            except APIError as exc:
                render_error(exc)
        if st.button("Delete conversation", type="secondary"):
            try:
                client.delete(f"/conversations/{selected_id}")
                st.session_state.pop("active_conversation", None)
                st.rerun()
            except APIError as exc:
                render_error(exc)


# --------------------------------------------------------------------------- approvals
def page_approvals(client: APIClient) -> None:
    st.header("Approvals (human-in-the-loop)")
    stats = client.get("/approvals/stats")
    cols = st.columns(6)
    for index, key in enumerate(("pending", "approved", "executed", "rejected", "expired", "failed")):
        cols[index].metric(key.title(), number(stats.get(key, 0)))

    status_filter = st.selectbox(
        "Status", ["all", "pending", "approved", "executing", "executed", "rejected", "expired", "failed"]
    )
    params: dict[str, Any] = {"limit": 100}
    if status_filter != "all":
        params["status"] = status_filter
    approvals = client.get("/approvals", **params).get("items", [])
    if not approvals:
        st.info("No approvals match this filter.")
        return

    for approval in approvals:
        label = (
            f"{status_badge(approval['status'])} · {approval['action_type']} · "
            f"{approval['summary'][:90]}"
        )
        with st.expander(label, expanded=approval["status"] == "pending"):
            info = st.columns(3)
            info[0].caption(f"Requested: {approval.get('created_at', '')[:19]}")
            info[1].caption(f"Expires: {approval.get('expires_at', '')[:19]}")
            info[2].caption(f"Execution: {approval.get('execution_status') or 'n/a'}")
            st.markdown(f"**Summary**\n\n{approval['summary']}")
            st.json(approval.get("payload") or {})
            if approval.get("execution_result"):
                st.subheader("Execution result")
                st.json(approval["execution_result"])
            if approval["status"] == "pending":
                reason = st.text_input("Decision reason", key=f"reason_{approval['id']}")
                approve_col, reject_col = st.columns(2)
                if approve_col.button(
                    "✅ Approve & execute", key=f"approve_{approval['id']}", type="primary", use_container_width=True
                ):
                    try:
                        client.post(f"/approvals/{approval['id']}/approve", {"reason": reason or None})
                        st.toast("Approval executed")
                        st.rerun()
                    except APIError as exc:
                        render_error(exc)
                if reject_col.button(
                    "🚫 Reject", key=f"reject_{approval['id']}", use_container_width=True
                ):
                    try:
                        client.post(f"/approvals/{approval['id']}/reject", {"reason": reason or None})
                        st.toast("Approval rejected")
                        st.rerun()
                    except APIError as exc:
                        render_error(exc)


# --------------------------------------------------------------------------- retailers
def page_retailers(client: APIClient, user: dict[str, Any]) -> None:
    st.header("Retailers")
    retailers = client.get("/business/retailers", limit=200).get("items", [])
    frame = pd.DataFrame(
        [
            {
                "Code": item["code"],
                "Name": item["name"],
                "City": item["city"],
                "Phone": item.get("phone") or "—",
                "Credit limit": money(item.get("credit_limit")),
                "Active": item.get("is_active"),
            }
            for item in retailers
        ]
    )
    if frame.empty:
        st.info("No retailers in scope.")
    else:
        st.dataframe(frame, hide_index=True, use_container_width=True)

    if user.get("role") != "manager":
        return

    st.divider()
    tabs = st.tabs(["Create retailer", "Invite user", "Assign retailer"])
    with tabs[0]:
        with st.form("create_retailer"):
            email = st.text_input("Email", key="cr_email")
            password = st.text_input("Temporary password", type="password", key="cr_password")
            full_name = st.text_input("Contact name", key="cr_name")
            retailer_name = st.text_input("Business name", key="cr_business")
            city = st.text_input("City", value="Riyadh", key="cr_city")
            phone = st.text_input("Phone", key="cr_phone")
            credit = st.number_input("Credit limit (SAR)", min_value=0.0, value=20000.0, step=1000.0)
            submitted = st.form_submit_button("Create retailer", type="primary")
        if submitted:
            try:
                client.post(
                    "/users/retailers",
                    {
                        "email": email.strip(),
                        "password": password,
                        "full_name": full_name.strip(),
                        "retailer_name": retailer_name.strip(),
                        "city": city.strip() or "Riyadh",
                        "phone": phone.strip() or None,
                        "credit_limit": credit,
                    },
                )
                st.toast("Retailer created")
                st.rerun()
            except APIError as exc:
                render_error(exc)

    with tabs[1]:
        with st.form("invite_user"):
            email = st.text_input("Email", key="inv_email")
            role = st.selectbox("Role", ["sales_rep", "retailer"])
            name = st.text_input("Full name", key="inv_name")
            region = st.text_input("Region (sales reps)", key="inv_region")
            city = st.text_input("City", value="Riyadh", key="inv_city")
            invited = st.form_submit_button("Send invitation")
        if invited:
            try:
                result = client.post(
                    "/users/invitations",
                    {
                        "email": email.strip(),
                        "role": role,
                        "full_name": name.strip() or None,
                        "region": region.strip() or None,
                        "city": city.strip() or None,
                    },
                )
                st.success("Invitation created.")
                if result.get("invitation_token"):
                    st.code(result["invitation_token"], language="text")
                else:
                    st.caption("The invitation token was emailed (or logged by the backend).")
            except APIError as exc:
                render_error(exc)

    with tabs[2]:
        try:
            reps = client.get("/users/sales-reps")
        except APIError:
            reps = []
        if not retailers or not reps:
            st.info("Create at least one retailer and sales representative first.")
        else:
            with st.form("assign_retailer"):
                retailer_id = st.selectbox(
                    "Retailer", [r["id"] for r in retailers], format_func=lambda v: next(r["name"] for r in retailers if r["id"] == v)
                )
                rep_id = st.selectbox(
                    "Sales representative", [r["id"] for r in reps], format_func=lambda v: next(r["full_name"] for r in reps if r["id"] == v)
                )
                assigned = st.form_submit_button("Assign")
            if assigned:
                try:
                    client.post("/users/assignments", {"retailer_id": retailer_id, "sales_rep_id": rep_id})
                    st.toast("Retailer assigned")
                    st.rerun()
                except APIError as exc:
                    render_error(exc)


# --------------------------------------------------------------------------- orders
def page_orders(client: APIClient) -> None:
    st.header("Orders")
    orders = client.get("/business/orders", limit=200).get("items", [])
    if not orders:
        st.info("No orders in scope.")
        return
    frame = pd.DataFrame(
        [
            {
                "Order": order["order_number"],
                "Retailer": order.get("retailer_name") or "—",
                "Status": status_badge(order["status"]),
                "Date": order["order_date"],
                "Total": money(order["total_amount"]),
            }
            for order in orders
        ]
    )
    st.dataframe(frame, hide_index=True, use_container_width=True)
    for order in orders:
        with st.expander(f"{order['order_number']} · {order.get('retailer_name') or ''}"):
            st.caption(f"Status: {status_badge(order['status'])} · Date: {order['order_date']}")
            items = pd.DataFrame(
                [
                    {
                        "SKU": item.get("sku") or "",
                        "Product": item.get("name") or "",
                        "Quantity": item["quantity"],
                        "Unit price": money(item["unit_price"]),
                        "Line total": money(item["line_total"]),
                    }
                    for item in order.get("items", [])
                ]
            )
            if not items.empty:
                st.dataframe(items, hide_index=True, use_container_width=True)
            if order.get("notes"):
                st.caption(order["notes"])


# --------------------------------------------------------------------------- inventory
def page_inventory(client: APIClient) -> None:
    st.header("Inventory")
    low_only = st.toggle("Low stock only", value=False)
    inventory = client.get("/business/inventory", limit=200, low_stock_only=low_only).get("items", [])
    if not inventory:
        st.info("No inventory positions match the filter.")
        return
    frame = pd.DataFrame(
        [
            {
                "SKU": item.get("sku") or "",
                "Product": item.get("product_name") or "",
                "Warehouse": item.get("warehouse_name") or "",
                "On hand": item["quantity"],
                "Reorder point": item["reorder_point"],
                "Safety stock": item["safety_stock"],
                "Low stock": "yes" if item.get("low_stock") else "no",
            }
            for item in inventory
        ]
    )
    st.dataframe(frame, hide_index=True, use_container_width=True)

    st.subheader("Catalogue")
    products = client.get("/business/products", limit=200).get("items", [])
    if products:
        catalogue = pd.DataFrame(
            [
                {
                    "SKU": product["sku"],
                    "Product": product["name"],
                    "Category": product.get("category") or "",
                    "Price": money(product["unit_price"]),
                    "Cost": money(product["cost_price"]),
                }
                for product in products
            ]
        )
        st.dataframe(catalogue, hide_index=True, use_container_width=True)


# --------------------------------------------------------------------------- deliveries
def page_deliveries(client: APIClient) -> None:
    st.header("Deliveries")
    deliveries = client.get("/business/deliveries", limit=200).get("items", [])
    if not deliveries:
        st.info("No deliveries planned.")
        return
    for delivery in deliveries:
        with st.expander(
            f"{delivery.get('vehicle_code') or delivery['vehicle_id'][:8]} · "
            f"{delivery['planned_date']} · {status_badge(delivery['status'])}"
        ):
            cols = st.columns(3)
            cols[0].caption(f"Driver: {delivery.get('driver_name') or '—'}")
            cols[1].caption(f"Distance: {delivery.get('total_distance_km') or '—'} km")
            cols[2].caption(f"Vehicle: {delivery.get('vehicle_code') or '—'}")
            if delivery.get("route_data"):
                st.json(delivery["route_data"])
            if delivery["status"] != "delivered" and st.button(
                "Mark delivered", key=f"deliver_{delivery['id']}"
            ):
                try:
                    client.post(f"/business/deliveries/{delivery['id']}/deliver")
                    st.toast("Delivery marked delivered")
                    st.rerun()
                except APIError as exc:
                    render_error(exc)

    vehicles = client.get("/business/vehicles")
    if vehicles:
        st.subheader("Fleet")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Code": v["code"],
                        "Name": v["name"],
                        "Capacity (units)": v["capacity_units"],
                        "Cost / km": money(v["cost_per_km"]),
                    }
                    for v in vehicles
                ]
            ),
            hide_index=True,
            use_container_width=True,
        )


# --------------------------------------------------------------------------- audit
def page_audit(client: APIClient) -> None:
    st.header("Audit log")
    action = st.text_input("Filter by action (optional)", placeholder="approval.approved")
    params: dict[str, Any] = {"limit": 200}
    if action.strip():
        params["action"] = action.strip()
    logs = client.get("/users/audit-logs", **params).get("items", [])
    if not logs:
        st.info("No audit entries match.")
        return
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "When": log["created_at"][:19],
                    "Action": log["action"],
                    "Resource": f"{log['resource_type']}:{log.get('resource_id') or '—'}",
                    "Status": log["status"],
                    "User": log.get("user_id") or "system",
                    "IP": log.get("ip_address") or "—",
                }
                for log in logs
            ]
        ),
        hide_index=True,
        use_container_width=True,
    )


# --------------------------------------------------------------------------- jobs
def page_jobs(client: APIClient) -> None:
    st.header("Background jobs")
    st.caption(
        "Jobs run on Celery workers. If Redis or a worker is unavailable the backend "
        "returns a clear error instead of pretending the job ran."
    )
    tasks = {
        "expire_approvals": "Expire timed-out approvals",
        "refresh_knowledge_index": "Rebuild the Qdrant knowledge index",
        "plan_daily_deliveries": "Plan tomorrow's delivery routes",
    }
    for task, label in tasks.items():
        cols = st.columns([3, 1])
        cols[0].write(label)
        if cols[1].button("Run", key=f"job_{task}"):
            try:
                result = client.post("/jobs", {"task": task})
                st.session_state[f"job_last_{task}"] = result["job_id"]
                st.success(f"Queued job `{result['job_id']}`")
            except APIError as exc:
                render_error(exc)
        job_id = st.session_state.get(f"job_last_{task}")
        if job_id and st.button("Check status", key=f"status_{task}"):
            try:
                st.json(client.get(f"/jobs/{job_id}"))
            except APIError as exc:
                render_error(exc)


# --------------------------------------------------------------------------- shell
def render_app(client: APIClient, user: dict[str, Any]) -> None:
    role = user.get("role", "retailer")
    st.sidebar.title("📦 DistriMind")
    st.sidebar.caption(ROLE_LABELS.get(role, role))
    st.sidebar.write(f"**{user.get('full_name', '')}**")
    st.sidebar.caption(user.get("email", ""))
    st.sidebar.divider()

    pages: list[str] = ["Dashboard", "Chat"]
    if role in {"manager", "sales_rep"}:
        pages += ["Retailers", "Orders", "Inventory"]
    if role == "manager":
        pages += ["Approvals", "Deliveries", "Audit", "Jobs"]

    page = st.sidebar.radio("Navigation", pages, key="page")
    st.sidebar.divider()
    if st.sidebar.button("Sign out", use_container_width=True):
        sign_out()

    try:
        if page == "Dashboard":
            page_dashboard(client, user)
        elif page == "Chat":
            page_chat(client, user)
        elif page == "Approvals":
            page_approvals(client)
        elif page == "Retailers":
            page_retailers(client, user)
        elif page == "Orders":
            page_orders(client)
        elif page == "Inventory":
            page_inventory(client)
        elif page == "Deliveries":
            page_deliveries(client)
        elif page == "Audit":
            page_audit(client)
        elif page == "Jobs":
            page_jobs(client)
    except SessionExpired:
        client.clear()
        st.session_state.pop("user", None)
        st.warning("Your session expired. Please sign in again.")
        st.rerun()
    except APIError as exc:
        render_error(exc)


def main() -> None:
    client = get_client()
    user = current_user()
    if not user:
        page_login()
        return
    render_app(client, user)


main()
