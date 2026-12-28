"""The protected third tab only loads content after a live server-side check."""
from pathlib import Path
import json
import re
import urllib.request
import urllib.error
import streamlit as st
import streamlit.components.v1 as components

URL = "https://baoxianyi-advisor.hongkanshang1.workers.dev"
TOKEN = re.compile(r"^[0-9a-f]{64}$")
store = components.declare_component("advisor_storage", path=str(Path(__file__).parent / "advisor_storage"))

def api(path, payload=None, token=None):
    headers = {"Content-Type": "application/json", "User-Agent": "baoxianyi-advisor/1.0"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(URL + path, json.dumps(payload or {}).encode(), headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=6) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        return {"ok": False, "unavailable": exc.code != 401, "limited": exc.code == 429}
    except Exception:
        return {"ok": False, "unavailable": True}

def clear():
    st.session_state["advisor_pending_cmd"] = "clear"
    st.session_state["advisor_token"] = ""

@st.fragment(run_every="2m")
def show():
    command = st.session_state.get("advisor_pending_cmd", "")
    current = st.session_state.get("advisor_token", "")
    saved = store(command=command, token=current if command == "save" else "", key="advisor_storage", default=None)
    if command:
        if saved is not None and saved == current:
            st.session_state["advisor_pending_cmd"] = ""
    elif saved is not None:
        current = saved if isinstance(saved, str) and TOKEN.fullmatch(saved) else ""
        st.session_state["advisor_token"] = current
    if current and TOKEN.fullmatch(current):
        result = api("/v1/session", token=current)
        if result.get("ok") is True:
            left, right = st.columns([4, 1])
            left.caption("已激活 · 本设备可免登录365天")
            if right.button("退出", key="advisor_logout"):
                answer = api("/v1/logout", token=current)
                if not answer.get("ok"):
                    st.warning("服务暂不可用，本设备将退出。")
                clear()
                st.rerun()
            # No rendering or caching of protected data before server authorization.
            import learning
            learning.show()
            return
        if result.get("unavailable"):
            st.warning("暂时无法验证访问权限，请稍后再试。前两个功能不受影响。")
            if st.button("重试", key="advisor_retry"):
                st.rerun()
            return
        clear()
        st.rerun()
    st.subheader("保险企业家成长中心")
    st.caption("团队专属资料 · 新人入职、业务资源、产品与团队发展")
    if saved is None and not command:
        st.caption("正在恢复本设备的登录状态…")
    with st.form("advisor_activation", clear_on_submit=True):
        code = st.text_input("激活码", type="password", max_chars=8, placeholder="请输入8位数字激活码")
        submitted = st.form_submit_button("进入成长中心", type="primary")
    st.caption("激活后本设备365天内免登录，不限制设备数量。请妥善保管激活码。")
    if submitted:
        if not re.fullmatch(r"[0-9]{8}",code.strip()):
            st.error("请输入8位数字激活码。")
            return
        result = api("/v1/activate", {"code": code.strip()})
        token = result.get("token", "")
        if result.get("ok") and isinstance(token, str) and TOKEN.fullmatch(token):
            st.session_state["advisor_token"] = token
            st.session_state["advisor_pending_cmd"] = "save"
            st.rerun()
        st.error("尝试次数过多，请稍后再试。" if result.get("limited") else "暂时无法连接，请稍后重试。" if result.get("unavailable") else "激活码无效或已被撤销，请联系管理员。")
