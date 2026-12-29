"""Administrator UI served at the app's hidden /admin route.
The password is forwarded only to the existing account's HTTPS authorization service.
Admin session tokens stay in this Streamlit session; no browser storage or cookies.
"""
import json
import re
import secrets
from datetime import datetime, timezone, timedelta
import urllib.error
import urllib.request
import streamlit as st

URL = "https://baoxianyi-advisor.hongkanshang1.workers.dev"
HKT = timezone(timedelta(hours=8))
TOKEN = re.compile(r"^\d{10}\.[0-9a-f]{64}\.[0-9a-f]{64}$")

def request(action, data=None, token=None):
    headers={"Content-Type":"application/json","User-Agent":"baoxianyi-advisor/1.0"}
    if token: headers["Authorization"]="Bearer "+token
    req=urllib.request.Request(URL+"/v1/admin/"+action,json.dumps(data or {},ensure_ascii=False).encode(),headers,method="POST")
    try:
        with urllib.request.urlopen(req,timeout=10) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        # Only recognized response codes; no raw errors/credentials rendered.
        return {"ok":False,"status":exc.code}
    except Exception:
        return {"ok":False,"status":503}

def reset():
    for key in ("entrepreneur_admin_token","entrepreneur_admin_code","entrepreneur_admin_nonce","entrepreneur_admin_notice"):
        st.session_state.pop(key,None)

def fail(response, *, login=False):
    status=response.get("status",503)
    if status==401:
        if login:
            st.error("密码不正确，请确认你在终端设置的管理员密码。")
        else:
            reset()
            st.session_state["entrepreneur_admin_error"]="后台登录已失效，请重新登录。"
            st.rerun()
    elif status==429:
        st.error("尝试次数过多，请稍后再试（最多15分钟）。")
    elif status==409:
        st.error("该生成操作已处理。如需重新生成，请再次提交。")
    elif status==400:
        st.error("请输入有效的人员备注或选择有效记录。")
    else:
        st.error("暂时无法连接管理服务，或后台密码尚未设置，请稍后再试。")

def show():
    st.title("保险企业家成长中心 · 管理后台")
    token=st.session_state.get("entrepreneur_admin_token","")
    if not isinstance(token,str) or not TOKEN.fullmatch(token):
        message=st.session_state.pop("entrepreneur_admin_error","")
        if message: st.warning(message)
        st.caption("仅限管理员。使用你在终端设置的管理员密码。")
        with st.form("entrepreneur_admin_login",clear_on_submit=True):
            password=st.text_input("管理员密码",type="password",max_chars=256)
            submit=st.form_submit_button("登录",type="primary")
        if submit:
            response=request("login",{"password":password})
            new_token=response.get("token","")
            if response.get("ok") is True and isinstance(new_token,str) and TOKEN.fullmatch(new_token):
                reset()
                st.session_state["entrepreneur_admin_token"]=new_token
                st.rerun()
            fail(response,login=True)
        return

    # Check authorization on every rerun before rendering data or actions.
    result=request("list",token=token)
    if result.get("ok") is not True:
        fail(result)
        return
    if st.button("退出后台",key="entrepreneur_admin_logout"):
        response=request("logout",token=token)
        reset()
        if not response.get("ok"):
            st.session_state["entrepreneur_admin_error"]="已退出本次会话；服务暂不可用。"
        st.rerun()
    st.caption("每人独立激活码，不限设备；每台设备激活后365天内免登录，撤销后所有设备访问失效。")
    notice=st.session_state.pop("entrepreneur_admin_notice","")
    if notice: st.success(notice)
    current=st.session_state.get("entrepreneur_admin_code")
    if current:
        st.success("已生成激活码，请立即复制并私下发送给对应人员。")
        st.code(current,language=None)
        st.caption("可在下方记录中随时查看有效激活码。请仅向对应人员私下发送。")
        if st.button("已复制，关闭提示",key="hide_new_code"):
            st.session_state.pop("entrepreneur_admin_code",None)
            st.rerun()
    st.subheader("功能开关")
    features=request("features",token=token)
    if features.get("ok") is not True:
        fail(features)
    else:
        enabled=features.get("estimate_enabled") is True
        with st.form("estimate_feature"):
            show_estimate=st.checkbox("显示免上传计划书",value=enabled,
                                      help="默认关闭。只控制免上传计划书入口，不影响上传计划书和数据采集。")
            save=st.form_submit_button("保存开关")
        if save:
            response=request("features/update",{"estimate_enabled":show_estimate},token)
            if response.get("ok") is True:
                st.session_state["entrepreneur_admin_notice"]="免上传计划书开关已保存。"
                st.rerun()
            fail(response)
    st.subheader("生成激活码")
    nonce=st.session_state.get("entrepreneur_admin_nonce") or secrets.token_hex(16)
    st.session_state["entrepreneur_admin_nonce"]=nonce
    with st.form("entrepreneur_admin_create",clear_on_submit=True):
        label=st.text_input("对应人员姓名或备注",max_chars=80,placeholder="输入该激活码对应的人")
        create=st.form_submit_button("生成激活码",type="primary")
    if create:
        if not label.strip():
            st.error("请填写对应人员姓名或备注。")
        else:
            response=request("create",{"label":label.strip(),"nonce":nonce},token)
            if response.get("ok") is True and isinstance(response.get("code"),str):
                st.session_state["entrepreneur_admin_code"]=response["code"]
                st.session_state["entrepreneur_admin_nonce"]=secrets.token_hex(16)
                st.rerun()
            if response.get("status")==409:
                st.session_state["entrepreneur_admin_nonce"]=secrets.token_hex(16)
            fail(response)
    st.subheader("激活码记录")
    rows=result.get("rows",[])
    if not isinstance(rows,list):
        st.error("记录无法加载，请稍后重试。")
        return
    if not rows:
        st.info("尚未生成激活码。")
        return
    table=[{"对应人员":r["label"],"激活码":r.get("code") or "待换发","生成时间（香港）":datetime.fromtimestamp(r["created"],HKT).strftime("%Y-%m-%d %H:%M")} for r in rows if not r["revoked"]]
    if table: st.dataframe(table,hide_index=True,use_container_width=True)
    else: st.info("目前没有有效激活码。")
    history=[{"对应人员":r["label"],"撤销时间（香港）":datetime.fromtimestamp(r["revoked"],HKT).strftime("%Y-%m-%d %H:%M")} for r in rows if r["revoked"]]
    if history:
        with st.expander("已撤销记录"):
            st.dataframe(history,hide_index=True,use_container_width=True)
    active={r["id"]:f'{r["label"]} · {r.get("code") or "待换发"}' for r in rows if not r["revoked"]}
    if not active: return
    st.subheader("撤销激活码")
    with st.form("entrepreneur_admin_revoke"):
        choice=st.selectbox("选择要撤销的人员",options=list(active),format_func=active.get)
        st.caption("撤销会让该激活码及所有已激活设备立即失去后续访问权限。")
        confirm=st.checkbox("确认撤销选中人员的激活码")
        revoke=st.form_submit_button("撤销激活码")
    if revoke:
        if not confirm:
            st.error("请先勾选确认。")
        else:
            response=request("revoke",{"id":choice},token)
            if response.get("ok") is True:
                st.session_state.pop("entrepreneur_admin_code",None)
                st.session_state["entrepreneur_admin_notice"]="激活码已撤销。"
                st.rerun()
            fail(response)
