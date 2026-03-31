import base64
import hashlib
import hmac
import json
import math
import os
import re
import boto3
import time
import traceback

# =========================
# CONFIG
# =========================

TOKEN_SECRET = os.getenv("TOKEN_SECRET", "pmis-secret-key")
TOKEN_TTL_SECONDS = 86400
PASSWORD_ITERATIONS = 120000

VALID_ROLES = {"seeker", "company", "admin"}

# =========================
# DYNAMODB
# =========================

dynamodb = boto3.resource("dynamodb")

users_table = dynamodb.Table("users")
profiles_table = dynamodb.Table("seeker_profiles")
internships_table = dynamodb.Table("internships")
applications_table = dynamodb.Table("applications")

# =========================
# ERROR CLASS
# =========================

class ApiError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message

# =========================
# RESPONSE BUILDER
# =========================

def build_response(status, data):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "OPTIONS,GET,POST,PUT"
        },
        "body": json.dumps(data)
    }

# =========================
# REQUEST HELPERS
# =========================

def parse_body(event):
    body = event.get("body")

    if not body:
        return {}

    # Support both direct dict payloads (tests/manual invokes) and JSON strings from API Gateway.
    if isinstance(body, (dict, list)):
        return body

    if event.get("isBase64Encoded"):
        body = base64.b64decode(body)

    if isinstance(body, bytes):
        body = body.decode()

    return json.loads(body)

def get_header(event, name):
    headers = event.get("headers") or {}
    lower = {k.lower(): v for k, v in headers.items()}
    return lower.get(name.lower())


def get_method_and_path(event):
    request_context = event.get("requestContext") or {}
    http_context = request_context.get("http") or {}

    method = (http_context.get("method") or event.get("httpMethod") or "").upper()
    path = event.get("rawPath") or event.get("path") or "/"

    if not path.startswith("/"):
        path = f"/{path}"

    stage = request_context.get("stage")
    if stage and stage != "$default":
        stage_prefix = f"/{stage}"
        if path == stage_prefix:
            path = "/"
        elif path.startswith(f"{stage_prefix}/"):
            path = path[len(stage_prefix):]

    return method, path

# =========================
# PASSWORD SECURITY
# =========================

def hash_password(password):
    salt = os.urandom(16)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        PASSWORD_ITERATIONS
    )

    return base64.b64encode(salt + digest).decode()

def verify_password(password, stored):
    raw = base64.b64decode(stored.encode())

    salt = raw[:16]
    digest = raw[16:]

    check = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        PASSWORD_ITERATIONS
    )

    return hmac.compare_digest(digest, check)

# =========================
# TOKEN AUTH
# =========================

def create_token(user_id, role, email):

    payload = {
        "uid": user_id,
        "role": role,
        "email": email,
        "exp": int(time.time()) + TOKEN_TTL_SECONDS
    }

    payload = json.dumps(payload).encode()

    signature = hmac.new(
        TOKEN_SECRET.encode(),
        payload,
        hashlib.sha256
    ).digest()

    return base64.b64encode(payload + signature).decode()

def decode_token(token):

    raw = base64.b64decode(token)

    payload = raw[:-32]
    signature = raw[-32:]

    expected = hmac.new(
        TOKEN_SECRET.encode(),
        payload,
        hashlib.sha256
    ).digest()

    if not hmac.compare_digest(signature, expected):
        raise ApiError(401, "Invalid token")

    data = json.loads(payload)

    if data["exp"] < time.time():
        raise ApiError(401, "Session expired")

    return data

def require_auth(event):

    header = get_header(event, "authorization")

    if not header:
        raise ApiError(401, "Missing token")

    token = header.replace("Bearer ", "")

    return decode_token(token)

# =========================
# RECOMMENDATION ENGINE
# =========================

def tokenize(text):
    if not text:
        return []
    return re.split(r"[ ,;/]+", text.lower())

def cosine_similarity(a, b):

    dot = sum(x * y for x, y in zip(a, b))

    normA = math.sqrt(sum(x * x for x in a))
    normB = math.sqrt(sum(x * x for x in b))

    if normA == 0 or normB == 0:
        return 0

    return dot / (normA * normB)

def skill_similarity(a, b):

    t1 = tokenize(a)
    t2 = tokenize(b)

    vocab = list(set(t1 + t2))

    vec1 = []
    vec2 = []

    for word in vocab:
        vec1.append(t1.count(word))
        vec2.append(t2.count(word))

    return cosine_similarity(vec1, vec2)

def compute_score(profile, internship):

    score = 0

    skill_score = skill_similarity(
        profile.get("skills", ""),
        internship.get("required_skills", "")
    )

    score += skill_score * 60

    if profile.get("gpa", 0) >= internship.get("min_gpa", 0):
        score += 20

    if profile.get("preferred_location") == internship.get("location"):
        score += 10

    if profile.get("preferred_mode") == internship.get("mode"):
        score += 10

    return round(score, 2)

# =========================
# API FUNCTIONS
# =========================

def signup(event):

    data = parse_body(event)

    role = data.get("role")
    email = data.get("email")
    password = data.get("password")

    if not role or not email or not password:
        raise ApiError(400, "Missing required fields")

    if role not in VALID_ROLES:
        raise ApiError(400, "Invalid role")

    existing = users_table.get_item(Key={"email": email})

    if existing.get("Item"):
        raise ApiError(409, "Email already exists")

    user_id = int(time.time() * 1000)

    users_table.put_item(
        Item={
            "email": email,
            "role": role,
            "password": hash_password(password),
            "user_id": user_id
        }
    )

    return {"message": "signup success"}

def login(event):

    data = parse_body(event)

    role = data.get("role")
    email = data.get("email")
    password = data.get("password")

    response = users_table.get_item(Key={"email": email})
    user = response.get("Item")

    if not user or user["role"] != role:
        raise ApiError(401, "Invalid credentials")

    if not verify_password(password, user["password"]):
        raise ApiError(401, "Invalid credentials")

    token = create_token(user["user_id"], role, email)

    return {"token": token}

def seeker_dashboard(user):

    response = profiles_table.get_item(Key={"user_id": user["uid"]})
    profile = response.get("Item")

    if not profile:
        return {"profile": None}

    internships = internships_table.scan().get("Items", [])

    rec = []

    for i in internships:

        if i.get("status") != "active":
            continue

        score = compute_score(profile, i)

        rec.append({
            "internship": i.get("role_title"),
            "company": i.get("company_name"),
            "score": score
        })

    rec.sort(key=lambda x: x["score"], reverse=True)

    return {"recommendations": rec}

# =========================
# ROUTER
# =========================

def dispatch(event):

    method, path = get_method_and_path(event)

    if method == "POST" and path == "/signup":
        return signup(event)

    if method == "POST" and path == "/login":
        return login(event)

    if method == "GET" and path == "/seeker/dashboard":
        user = require_auth(event)
        return seeker_dashboard(user)

    raise ApiError(404, "Route not found")

# =========================
# LAMBDA ENTRY
# =========================

def lambda_handler(event, context):

    try:
        method, _ = get_method_and_path(event)

        if method == "OPTIONS":
            return build_response(200, {"ok": True})

        result = dispatch(event)

        return build_response(200, result)

    except ApiError as e:
        return build_response(e.status, {"error": e.message})

    except Exception:
        traceback.print_exc()
        return build_response(500, {"error": "Internal server error"})
