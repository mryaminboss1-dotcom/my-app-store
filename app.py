# TYNEX LIKE API
# Original credit: ZEXXY | Modified by: TYNEX
from flask import Flask, request, jsonify
import asyncio
import os
import json
import random
import time
import binascii
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

import aiohttp
import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
from google.protobuf.message import DecodeError

import like_pb2
import uid_generator_pb2
import visit_count_pb2

app = Flask(__name__)

BRAND = "TYNEX"

# API key: set API_KEY in Vercel Environment Variables (default: TYNEX)
VALID_API_KEYS = {os.environ.get("API_KEY", "TYNEX")}

# Set VERIFY_SSL=0 in env only if the game server rejects the certificate
VERIFY_SSL = os.environ.get("VERIFY_SSL", "1") != "0"
REQUEST_TIMEOUT = 10

# Goal per /like call: keep sending from ALL accounts (in rounds) until this
# many likes were really added, never more than this. 0 DAILY_LIMIT = no limit.
TARGET_LIKES = int(os.environ.get("LIKE_TARGET", "220"))
CONCURRENCY = int(os.environ.get("CONCURRENCY", "60"))
TIME_BUDGET = int(os.environ.get("TIME_BUDGET", "35"))   # seconds, no new round after this
daily_limit = int(os.environ.get("DAILY_LIMIT", "0"))    # 0 = unlimited
used_count = 0
_last_reset_day = None

IST = timezone(timedelta(hours=5, minutes=30))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _reset_if_new_day():
    """Reset the counter every day at 4:00 AM IST."""
    global used_count, _last_reset_day
    day = (datetime.now(IST) - timedelta(hours=4)).date()
    if day != _last_reset_day:
        _last_reset_day = day
        used_count = 0


def load_tokens(region):
    try:
        if region == "IND":
            name = "token_ind.json"
        elif region in {"BR", "US", "SAC", "NA"}:
            name = "token_br.json"
        else:
            name = "token_bd.json"
        with open(os.path.join(BASE_DIR, name), "r") as f:
            tokens = json.load(f)
        return tokens
    except Exception as e:
        app.logger.error(f"Error loading tokens for region {region}: {e}")
        return None


def encrypt_message(plaintext):
    try:
        key = b'4>!?DMF*4U+:T$.4'
        iv = b'tru1*eN!tIC.b}j~'
        cipher = AES.new(key, AES.MODE_CBC, iv)
        padded_message = pad(plaintext, AES.block_size)
        encrypted_message = cipher.encrypt(padded_message)
        return binascii.hexlify(encrypted_message).decode('utf-8')
    except Exception as e:
        app.logger.error(f"Error encrypting message: {e}")
        return None


def create_protobuf_message(user_id, region):
    try:
        message = like_pb2.like()
        message.uid = int(user_id)
        message.region = region
        return message.SerializeToString()
    except Exception as e:
        app.logger.error(f"Error creating protobuf message: {e}")
        return None


def _headers(token):
    return {
        "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 9; ASUS_Z01QD Build/PI)",
        "Connection": "Keep-Alive",
        "Accept-Encoding": "gzip",
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/x-www-form-urlencoded",
        "Expect": "100-continue",
        "X-Unity-Version": "2018.4.11f1",
        "X-GA": "v1 1",
        "ReleaseVersion": "OB56",
    }


async def send_request(encrypted_uid, token, url):
    try:
        edata = bytes.fromhex(encrypted_uid)
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                url, data=edata, headers=_headers(token), ssl=VERIFY_SSL
            ) as response:
                await response.read()
                return response.status
    except Exception as e:
        app.logger.error(f"Exception in send_request: {e}")
        return None


async def send_multiple_requests(uid, region, url, tokens):
    """One like request per token in `tokens` (a list of token strings)."""
    try:
        protobuf_message = create_protobuf_message(uid, region)
        if protobuf_message is None:
            return []
        encrypted_uid = encrypt_message(protobuf_message)
        if encrypted_uid is None:
            return []
        sem = asyncio.Semaphore(CONCURRENCY)

        async def one(tok):
            async with sem:
                return await send_request(encrypted_uid, tok, url)

        return await asyncio.gather(*[one(t) for t in tokens])
    except Exception as e:
        app.logger.error(f"Exception in send_multiple_requests: {e}")
        return []


def create_protobuf(uid):
    try:
        message = uid_generator_pb2.uid_generator()
        message.saturn_ = int(uid)
        message.garena = 1
        return message.SerializeToString()
    except Exception as e:
        app.logger.error(f"Error creating uid protobuf: {e}")
        return None


def enc(uid):
    protobuf_data = create_protobuf(uid)
    if protobuf_data is None:
        return None
    return encrypt_message(protobuf_data)


def _base_url(region):
    if region == "IND":
        return "https://client.ind.freefiremobile.com"
    if region in {"BR", "US", "SAC", "NA"}:
        return "https://client.us.freefiremobile.com"
    return "https://clientbp.ppmainecoonghj.com"


def make_request(encrypt, region, token):
    try:
        url = _base_url(region) + "/GetPlayerPersonalShow"
        edata = bytes.fromhex(encrypt)
        response = requests.post(
            url, data=edata, headers=_headers(token),
            verify=VERIFY_SSL, timeout=REQUEST_TIMEOUT,
        )
        decoded = visit_count_pb2.Info()
        decoded.ParseFromString(response.content)
        return decoded
    except DecodeError as e:
        app.logger.error(f"DecodeError: {e}")
        return None
    except Exception as e:
        app.logger.error(f"Error in make_request: {e}")
        return None


def _json(data, status=200):
    return app.response_class(
        response=json.dumps(data, separators=(',', ':')),
        status=status,
        mimetype='application/json',
    )


@app.route('/', methods=['GET'])
def home():
    return jsonify({
        "name": f"{BRAND} LIKE API",
        "endpoints": ["/like?key=KEY&uid=UID&region=REGION", "/remain"],
        "credit": BRAND,
    })


@app.route('/like', methods=['GET'])
def handle_requests():
    global used_count
    _reset_if_new_day()

    api_key = request.args.get("key")
    if api_key not in VALID_API_KEYS:
        return _json(OrderedDict([
            ("error", "Invalid or missing API key"),
            ("status", 3),
        ]), 401)

    uid = request.args.get("uid")
    region = request.args.get("region", "").upper()
    if not uid or not region:
        return {"error": "UID and region are required"}, 400
    if not uid.isdigit():
        return {"error": "UID must be numeric"}, 400

    if daily_limit > 0 and used_count >= daily_limit:
        return _json(OrderedDict([
            ("error", "Daily limit reached"),
            ("status", 4),
            ("daily_limit", daily_limit),
            ("used", used_count),
            ("remaining", 0),
        ]), 429)

    try:
        tokens = load_tokens(region)
        if not tokens:
            raise Exception(
                f"Token file for region {region} is missing or empty. "
                "Add token_ind.json / token_br.json / token_bd.json"
            )
        pool = [t["token"] for t in tokens if t.get("token")]
        random.shuffle(pool)          # spread the load over all accounts
        encrypted_uid = enc(uid)
        if encrypted_uid is None:
            raise Exception("Encryption of UID failed.")

        # current like count (try a few tokens in case some are expired)
        before = None
        for tk in pool[:5]:
            before = make_request(encrypted_uid, region, tk)
            if before is not None:
                break
        if before is None:
            raise Exception("Failed to get initial info (tokens expired or UID not found).")
        before_like = before.AccountInfo.Likes
        current = before_like
        info_token = tk

        like_url = _base_url(region) + "/LikeProfile"
        deadline = time.time() + TIME_BUDGET
        pos = sent = ok_http = 0
        while pos < len(pool) and time.time() < deadline:
            need = TARGET_LIKES - (current - before_like)
            if need <= 0:
                break                                   # target reached: stop, never exceed it
            batch = pool[pos:pos + need]                # never more requests than still needed
            pos += len(batch)
            results = asyncio.run(send_multiple_requests(uid, region, like_url, batch))
            sent += len(batch)
            ok_round = sum(1 for r in results if r == 200)
            ok_http += ok_round
            after_round = make_request(encrypted_uid, region, info_token)
            if after_round is not None:
                current = after_round.AccountInfo.Likes
            else:                                       # info failed: estimate from HTTP 200s
                current += ok_round

        after = make_request(encrypted_uid, region, info_token)
        final_like = after.AccountInfo.Likes if after is not None else current
        like_given = final_like - before_like
        status = 1 if like_given > 0 else 2
        if status == 1:
            used_count += 1
        src = after if after is not None else before

        return _json(OrderedDict([
            ("LikesGivenByAPI", like_given),
            ("LikesafterCommand", final_like),
            ("LikesbeforeCommand", before_like),
            ("PlayerNickname", src.AccountInfo.PlayerNickname),
            ("Level", src.AccountInfo.Levels),
            ("Region", src.AccountInfo.PlayerRegion),
            ("UID", src.AccountInfo.UID),
            ("TargetLikes", TARGET_LIKES),
            ("TargetReached", like_given >= TARGET_LIKES),
            ("RequestsSent", sent),
            ("AccountsAvailable", len(pool)),
            ("status", status),
            ("credit", BRAND),
        ]))

    except Exception as e:
        app.logger.error(f"Error: {e}")
        return {"error": str(e)}, 500


@app.route('/remain', methods=['GET'])
def remain_info():
    _reset_if_new_day()
    return jsonify({
        "daily_limit": daily_limit if daily_limit > 0 else "unlimited",
        "remaining": max(daily_limit - used_count, 0) if daily_limit > 0 else "unlimited",
        "used": used_count,
        "target_per_call": TARGET_LIKES,
        "reset_info": "4:00 AM IST",
        "credit": BRAND,
    })


if __name__ == '__main__':
    app.run(debug=False)
