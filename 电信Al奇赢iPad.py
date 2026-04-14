import time
import json
import base64
import hashlib
import random
import string
import urllib.parse
import re
import os
from collections import OrderedDict
from curl_cffi import requests  
from Crypto.Cipher import AES, DES3, PKCS1_v1_5
from Crypto.Util.Padding import pad, unpad
from Crypto.PublicKey import RSA
#傻子传谣。当然智者跑本的，也最好看看，虽说开源的，但也有傻子信

# ===================== 【必填配置】修改这里 =====================
TEST_ACCOUNTS = os.getenv("chinaTelecomAccount", "")
CHANNEL_ID = "156000008353"
ACTIVITY_ID = "ai096"
TEMPLATE_ID = "ve_3949"
TEMPLATE_CONF_ID = "2JCg"
FAKE_VIDEO_ID = "" # 
LOTTERY_COST_SCORE = 20
# ==============================================================

# ================= 加解密核心 =================
def md5(t): return hashlib.md5(t.encode()).hexdigest()

def rsa_encrypt(t):
    pub = """-----BEGIN PUBLIC KEY-----
MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDBkLT15ThVgz6/NOl6s8GNPofdWzWbCkWnkaAm7O2LjkM1H7dMvzkiqdxU02jamGRHLX/ZNMCXHnPcW/sDhiFCBN18qFvy8g6VYb9QtroI09e176s+ZCtiv7hbin2cCTj99iUpnEloZm19lwHyo69u5UMiPMpq0/XKBO8lYhN/gwIDAQAB
-----END PUBLIC KEY-----"""
    return base64.b64encode(PKCS1_v1_5.new(RSA.import_key(pub)).encrypt(t.encode())).decode()

def des3_op(t, decrypt=False):
    key = b"1234567`90koiuyhgtfrdews"
    c = DES3.new(key, DES3.MODE_CBC, b"\x00"*8)
    if decrypt: 
        try: return unpad(c.decrypt(bytes.fromhex(t)), 8).decode()
        except: return t
    return c.encrypt(pad(t.encode(), 8)).hex()

class ImCrypto:
    def __init__(self):
        self.ts = str(int(time.time() * 1000))
        self.rdm = ''.join(random.choices(string.ascii_lowercase + string.digits, k=16))
        m_ts = md5(self.ts)
        self.key_h = md5(base64.b64encode((m_ts + self.rdm).encode()).decode() + self.rdm)
        self.e_k = md5(base64.b64encode(self.rdm.encode()).decode() + m_ts + self.key_h)[:16]
        self.e_i = md5(base64.b64encode(self.ts.encode()).decode() + md5(self.rdm) + self.key_h)[:16]

    def encrypt(self, d):
        s = json.dumps(d, separators=(',', ':'), ensure_ascii=False)
        c = AES.new(self.e_k.encode(), AES.MODE_CBC, self.e_i.encode())
        return base64.b64encode(c.encrypt(pad(s.encode('utf-8'), 16))).decode()

    def decrypt(self, t):
        try:
            d_k = md5(base64.b64encode(self.ts.encode()).decode() + self.key_h + md5(self.rdm))[:16]
            d_i = md5(base64.b64encode(self.rdm.encode()).decode() + self.key_h + md5(self.ts))[:16]
            c = AES.new(d_k.encode(), AES.MODE_CBC, d_i.encode())
            return unpad(c.decrypt(base64.b64decode(t)), 16).decode('utf-8')
        except: return t

def check_and_update_token(res, current_token):
    new_auth = res.headers.get("authorization") or res.headers.get("Authorization")
    if new_auth:
        new_token = new_auth.replace("Bearer ", "").strip()
        if new_token and new_token != current_token:
            print("🔄 [拦截器] 捕获到下发的刷新 Token，已动态更新凭证！")
            return new_token
    return current_token

def get_headers(crypto_inst, token="", is_share=False):
    ref = f"https://ai.imusic.cn/h5v/fusion/ai-luck-win-share?videoId={FAKE_VIDEO_ID}&cc={CHANNEL_ID}" if is_share else f"https://ai.imusic.cn/h5v/fusion/ai-luck-win?cc={CHANNEL_ID}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://ai.imusic.cn",
        "Referer": ref,
        "sec-ch-ua": '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
        "sec-ch-ua-mobile": "?1",
        "sec-ch-ua-platform": '"Android"',
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
        "imencrypt": "1",
        "imtimestamp": crypto_inst.ts,
        "imrandomnum": crypto_inst.rdm,
        "imencryptkey": crypto_inst.key_h,
        "Accept-Language": "zh-CN,zh;q=0.9"
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers

# ===================== 【已优化】账号解析函数，兼容#和@分隔 =====================
def parse_accounts(raw_text):
    accounts = []
    if not raw_text.strip():
        raise ValueError("未填写任何账号，请在青龙环境变量 chinaTelecomAccount 中填写 手机号#密码 格式")
        
    normalized = raw_text.replace("\r", "\n").replace("&", "\n")
    for part in normalized.split("\n"):
        item = part.strip()
        if not item:
            continue
            
        # 兼容 # 和 @ 两种分隔符
        if "#" in item:
            phone, password = item.split("#", 1)
        elif "@" in item:
            phone, password = item.split("@", 1)
        else:
            raise ValueError(f"账号格式错误，支持 手机号#密码 或 手机号@密码: {item}")
            
        phone = phone.strip()
        password = password.strip()
        if not phone or not password:
            raise ValueError(f"账号格式错误，手机号或密码为空: {item}")
        accounts.append((phone, password))
        
    return accounts


def do_login(session, crypto_inst, phone, password):
    print("--- 1. 电信登录 & 获取凭证 ---")
    ts_l = time.strftime("%Y%m%d%H%M%S")
    en_p = "".join(chr(ord(c)+2) for c in phone)
    en_pwd = "".join(chr(ord(c)+2) for c in password)
    
    login_body = {
        "headerInfos": {"code": "userLoginNormal", "timestamp": ts_l, "shopId": "20002", "source": "110003", "sourcePassword": "Sid98s", "userLoginName": en_p, "clientType": "#11.3.0#channel50#iPhone 14 Pro Max#"},
        "content": {"fieldData": {"loginType": "4", "loginAuthCipherAsymmertric": rsa_encrypt(f"iPhone 14 15.4.{crypto_inst.rdm[:12]}{phone}{ts_l}{password}0$$$0."), "deviceUid": crypto_inst.rdm, "phoneNum": en_p, "authentication": en_pwd}}
    }
    res_l = session.post("https://appgologin.189.cn:9031/login/client/userLoginNormal", json=login_body).json()
    
    if res_l.get("responseData", {}).get("resultCode") != "0000":
        print(f"❌ 电信账密登录失败: {res_l}")
        raise Exception("Telecom Login Fail")
    
    l_succ = res_l["responseData"]["data"]["loginSuccessResult"]
    tk_val, uid = l_succ['token'], l_succ['userId']
    print("✓ 账密验证通过，正在换取 Ticket...")

    xml = f"<Request><HeaderInfos><Code>getSingle</Code><Timestamp>{ts_l}</Timestamp><BroadAccount></BroadAccount><BroadToken></BroadToken><ClientType>#9.6.1#channel50#iPhone 14 Pro Max#</ClientType><ShopId>20002</ShopId><Source>110003</Source><SourcePassword>Sid98s</SourcePassword><Token>{tk_val}</Token><UserLoginName>{phone}</UserLoginName></HeaderInfos><Content><Attach>test</Attach><FieldData><TargetId>{des3_op(str(uid))}</TargetId><Url>4a6862274835b451</Url></FieldData></Content></Request>"
    res_xml = session.post("https://appgologin.189.cn:9031/map/clientXML", data=xml, headers={"Content-Type": "application/xml"}).text
    
    tk_match = re.search(r'<Ticket>(.*?)</Ticket>', res_xml)
    if not tk_match:
        print("❌ Ticket 获取失败！")
        raise Exception("Ticket Regex Match Fail")
    
    ticket = des3_op(tk_match.group(1), decrypt=True)

    print("--- 2. SSO 登录 & 身份指纹激活 ---")
    sso_data = {"portal":"45","channelId":CHANNEL_ID,"ticket":ticket,"user118100cn":"user118100cn"}
    res_sso = session.post("https://ai.imusic.cn/vapi/vue_login/sso_login_v2", json=sso_data).json()
    
    return res_sso.get("token"), res_sso.get("mobile"), res_sso.get("enDataCode"), ticket

def warmup_session(session, crypto_inst, token, mobile):
    print("--- 3. 环境全量模拟 (Warmup) ---")
    active_token = token
    
    h_share = get_headers(crypto_inst, active_token, is_share=True)
    res1 = session.post(f"https://ai.imusic.cn/vapi/new_member/get_user_info?channelId={CHANNEL_ID}&portal=45&mobile={mobile}", headers=h_share, data="")
    active_token = check_and_update_token(res1, active_token)
    
    h_share = get_headers(crypto_inst, active_token, is_share=True)
    res2 = session.post(f"https://ai.imusic.cn/vapi/vrbt/check_user_state?mobile={mobile}&is4G=1&is5G=1&isDX=1&channelId={CHANNEL_ID}&portal=45", headers=h_share, data="")
    active_token = check_and_update_token(res2, active_token)
    
    en_init = crypto_inst.encrypt({"channelId": CHANNEL_ID, "portal": "45", "mobile": mobile, "method": "init"})
    h_share = get_headers(crypto_inst, active_token, is_share=True)
    res3 = session.post(f"https://ai.imusic.cn/hapi/en/api?formData={urllib.parse.quote(en_init)}", headers=h_share, data="")
    active_token = check_and_update_token(res3, active_token)
    
    ugc_p = crypto_inst.encrypt({"channelId": CHANNEL_ID, "portal": "45", "mobile": mobile})
    h_share = get_headers(crypto_inst, active_token, is_share=True)
    res4 = session.post(f"https://ai.imusic.cn/hapi/diy_ugc/imu/get_ugc_info?formData={urllib.parse.quote(ugc_p)}", headers=h_share, data="")
    active_token = check_and_update_token(res4, active_token)

    time.sleep(0.5)
    return active_token

def query_template_meta(session, token):
    h = get_headers(ImCrypto(), token, is_share=False)
    res = session.post(
        f"https://ai.imusic.cn/hapi/de/api?pageNo=1&pageSize=50&activityId={ACTIVITY_ID}&apiName=diy%2FDiyVideoApi%2FqueryActRecommendTemplateList&channelId={CHANNEL_ID}&portal=45",
        headers=h,
        data=""
    )
    data = res.json()
    for item in data.get("data", {}).get("list", []):
        if item.get("templateId") == TEMPLATE_ID:
            return {
                "templateConfId": item.get("templateConfId") or TEMPLATE_CONF_ID,
                "userWords": item.get("userWords") or "古风插画，姐姐坐在秋千上。",
                "videoName": item.get("videoName") or "创作",
                "background": item.get("background") or "",
                "isAI": 1 if str(item.get("isAI", 0)) == "1" else 0,
                "arrangeId": item.get("arrangeId") or "",
            }
    return {
        "templateConfId": TEMPLATE_CONF_ID,
        "userWords": "古风插画，姐姐坐在秋千上。",
        "videoName": "创作",
        "background": "",
        "isAI": 0,
        "arrangeId": "",
    }


def post_encrypted_api(session, crypto_inst, token, api_path, payload, is_share=False):
    enc_str = crypto_inst.encrypt(payload)
    api_url = f"https://ai.imusic.cn{api_path}?formData={urllib.parse.quote(enc_str)}"
    h = get_headers(crypto_inst, token, is_share=is_share)
    res = session.post(api_url, headers=h, data="")
    return res, check_and_update_token(res, token)


def send_stat_message(session, crypto_inst, token, mobile, actname, actparam):
    payload = OrderedDict([
        ("channelId", CHANNEL_ID),
        ("portal", "45"),
        ("mobile", mobile),
        ("actname", actname),
        ("actparam", actparam),
        ("sid", "")
    ])
    return post_encrypted_api(session, crypto_inst, token, "/vapi/vue_stat/sendMessage", payload, is_share=False)


def query_fun_play_score(session, crypto_inst, token, mobile):
    res, active_token = post_encrypted_api(
        session,
        crypto_inst,
        token,
        "/hapi/en/api",
        OrderedDict([
            ("activityId", ACTIVITY_ID),
            ("mobile", mobile),
            ("apiName", "act/LaborApi/getFunPlayTotalScoreOrRemainingScore"),
            ("channelId", CHANNEL_ID),
            ("portal", "45")
        ]),
        is_share=False
    )
    dec_text = crypto_inst.decrypt(res.text)
    score_data = {}
    try:
        score_data = json.loads(dec_text).get("data", {}) or {}
        print(f"📊 当前积分: totalScore={score_data.get('totalScore', '')}, remainingScore={score_data.get('remainingScore', '')}")
    except Exception:
        pass
    return active_token, score_data


def run_lottery(session, crypto_inst, token, mobile):
    active_token, score_data = query_fun_play_score(session, crypto_inst, token, mobile)
    try:
        remaining_score = int(score_data.get("remainingScore") or 0)
    except Exception:
        remaining_score = 0

    lottery_count = remaining_score // LOTTERY_COST_SCORE
    print(f"🎰 可用积分={remaining_score}，按每次{LOTTERY_COST_SCORE}积分计算，可抽奖 {lottery_count} 次")
    if lottery_count <= 0:
        return active_token

    for index in range(1, lottery_count + 1):
        res, active_token = post_encrypted_api(
            session,
            crypto_inst,
            active_token,
            "/hapi/en/api",
            OrderedDict([
                ("activityId", ACTIVITY_ID),
                ("mobile", mobile),
                ("apiName", "act/LaborApi/funPlayFestivalLottery"),
                ("channelId", CHANNEL_ID),
                ("portal", "45")
            ]),
            is_share=False
        )
        dec_text = crypto_inst.decrypt(res.text)
        print(f"🎁 第{index}次抽奖结果: {dec_text}")
        time.sleep(0.2)

    return active_token


def premake_prepare(session, crypto_inst, token, mobile, template_meta):
    active_token = token

    res_pkg, active_token = post_encrypted_api(
        session,
        crypto_inst,
        active_token,
        "/hapi/en/api",
        OrderedDict([
            ("channelId", CHANNEL_ID),
            ("portal", "45"),
            ("mobile", mobile),
            ("templateId", TEMPLATE_ID),
            ("aid", ACTIVITY_ID),
            ("apiName", "ismp/IsmpApi/queryAiMakePkgInfo")
        ]),
        is_share=False
    )

    stat_events = [
        ("page_vring_index", f"玩转AI赢手机_activityID_{ACTIVITY_ID}_entrance_{CHANNEL_ID}"),
        ("activity_vring_make_1.9", f"_activityID_{ACTIVITY_ID}_templateID_{TEMPLATE_ID}_entrance_{CHANNEL_ID}_templateconfID_{template_meta['templateConfId']}"),
        ("activity_2603AI-meet_25.1", f"activityID_{ACTIVITY_ID}_undefined_templateID_{TEMPLATE_ID}_entrance_{CHANNEL_ID}_templateconfID_{template_meta['templateConfId']}"),
        ("page_2511AI-makeonekey_9", f"activityID_{ACTIVITY_ID}_templateID_{TEMPLATE_ID}_entrance_{CHANNEL_ID}_templateConfID_{template_meta['templateConfId']}"),
        ("page_2511AI-makeonekey_3", f"activityID_{ACTIVITY_ID}_templateID_{TEMPLATE_ID}_entrance_{CHANNEL_ID}_templateConfID_{template_meta['templateConfId']}"),
    ]
    for actname, actparam in stat_events:
        _, active_token = send_stat_message(session, crypto_inst, active_token, mobile, actname, actparam)
        time.sleep(0.08)

    return active_token


def make_request(session, crypto_inst, token, mobile, en_code, template_meta):
    rand_name = f"{template_meta['videoName']}{random.randint(100000, 999999)}"
    payload = OrderedDict([
        ("channelId", CHANNEL_ID), ("portal", "45"), ("mobile", mobile),
        ("openId", ""), ("makeId", ""), ("background", template_meta.get("background", "")), ("userPhotos", ""),
        ("userWords", template_meta["userWords"]),
        ("templateName", rand_name), ("videoName", rand_name),
        ("templateId", TEMPLATE_ID), ("templateConfId", template_meta["templateConfId"]), ("aid", ACTIVITY_ID),
        ("inviterMobile", en_code), ("isAI", template_meta.get("isAI", 0)), ("aiPack", 0), ("arrangeId", template_meta.get("arrangeId", "")),
        ("autoOrderUgc", 0), ("aiGatewayImagMakeId", ""), ("fromType", ""),
        ("sessionId", ""), ("voice", ""), ("invitationCode", en_code)
    ])
    print(f"🧩 当前模板参数: templateId={TEMPLATE_ID}, templateConfId={template_meta['templateConfId']}, isAI={template_meta.get('isAI', 0)}, arrangeId={template_meta.get('arrangeId', '')!s}, background={template_meta.get('background', '')!r}")
    enc_str = crypto_inst.encrypt(payload)
    api_url = f"https://ai.imusic.cn/hapi/diy_video/au/template_make_add_v2?formData={urllib.parse.quote(enc_str)}"

    h = get_headers(crypto_inst, token, is_share=False)
    return session.post(api_url, headers=h, data="")

def run_single_account(phone, password):
    print(f"\n{'=' * 20} 开始处理账号 {phone} {'=' * 20}")

    session = requests.Session(impersonate="chrome120")
    
    global_crypto = ImCrypto()

    session.cookies.set('cc', CHANNEL_ID, domain='ai.imusic.cn')
    session.cookies.set('imusic', f'118100{int(time.time()*1000)}', domain='ai.imusic.cn')
    session.cookies.set('loginState', 'true', domain='ai.imusic.cn')

    try:
        token, mobile, en_code, ticket = do_login(session, global_crypto, phone, password)
        en_code = "d77dc2521e1fd11930919674ec88314f7729b5b7eb2c111f7856d33bb552acce"

        active_token = warmup_session(session, global_crypto, token, mobile)
        template_meta = query_template_meta(session, active_token)
        active_token = premake_prepare(session, global_crypto, active_token, mobile, template_meta)

        res = make_request(session, global_crypto, active_token, mobile, en_code, template_meta)
        active_token = check_and_update_token(res, active_token)
        
        resp_text = global_crypto.decrypt(res.text)

        if "10013" in resp_text:
            trace_id = json.loads(resp_text).get("imuTraceId")
            h_rem = get_headers(global_crypto, active_token, True)

            _, active_token = send_stat_message(
                session,
                global_crypto,
                active_token,
                mobile,
                "page_vring_index",
                f"玩转AI赢手机_activityID_{ACTIVITY_ID}_entrance_{CHANNEL_ID}"
            )
            time.sleep(0.05)
            _, active_token = send_stat_message(
                session,
                global_crypto,
                active_token,
                mobile,
                "activity_vring_make_1.9",
                f"_activityID_{ACTIVITY_ID}_entrance_{CHANNEL_ID}"
            )

            rem_en = global_crypto.encrypt({"method": "remedy", "traceId": trace_id, "mobile": mobile})
            res_rem = session.post(f"https://ai.imusic.cn/hapi/en/api?formData={urllib.parse.quote(rem_en)}", headers=h_rem, data="")
            active_token = check_and_update_token(res_rem, active_token)

            res_refresh = session.post("https://ai.imusic.cn/vapi/vue_login/sso_login_v2", json={"portal":"45","channelId":CHANNEL_ID,"ticket":ticket,"user118100cn":"user118100cn"}).json()
            active_token = res_refresh.get("token")
            active_token = premake_prepare(session, global_crypto, active_token, mobile, template_meta)

            time.sleep(1)

            res_final = make_request(session, global_crypto, active_token, mobile, en_code, template_meta)
            final_text = global_crypto.decrypt(res_final.text)
            print(f"🎉 最终响应结果: {final_text}")
            if '"code":"0000"' in final_text:
                active_token = check_and_update_token(res_final, active_token)
                active_token = run_lottery(session, global_crypto, active_token, mobile)
        else:
            print("✅ 任务提交成功！")
            active_token = run_lottery(session, global_crypto, active_token, mobile)

        print(f"✅ 账号 {phone} 处理完成")
    except Exception as e:
        print(f"💥 账号 {phone} 程序崩溃，原因: {str(e)}")


def run():
    accounts = parse_accounts(TEST_ACCOUNTS)
    print(f"共解析到 {len(accounts)} 个账号")
    for idx, (phone, password) in enumerate(accounts, start=1):
        print(f"\n#### [{idx}/{len(accounts)}] ####")
        run_single_account(phone, password)

if __name__ == "__main__":
    run()