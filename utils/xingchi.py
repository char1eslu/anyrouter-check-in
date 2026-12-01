"""星驰 Sub2API 签到与刷新会话。"""

import base64
import hashlib
import json
import os
from pathlib import Path

import httpx
from cryptography.fernet import Fernet

from utils.config import AccountConfig


async def check_in_xingchi(account: AccountConfig, account_name: str, session_dir: Path):
	before = None

	def failure(message):
		print(f'[FAILED] {account_name}: {message}')
		return False, before, {'success': False, 'error': message}

	try:
		seed = account.refresh_token
		if not seed or not account.api_user:
			return failure('Xingchi requires refresh_token and api_user in XINGCHI_ACCOUNTS')
		cipher = Fernet(base64.urlsafe_b64encode(hashlib.sha256(b'Xingchi refresh cache\0' + seed.encode()).digest()))
		path = session_dir / f'xingchi-{hashlib.sha256(seed.encode()).hexdigest()}.enc'
		refresh_token = seed
		if path.exists():
			refresh_token = json.loads(cipher.decrypt(path.read_bytes()))['refresh_token']

		async with httpx.AsyncClient(base_url='https://xingchiapi.com', timeout=30, follow_redirects=False) as client:
			response = await client.post('/api/v1/auth/refresh', json={'refresh_token': refresh_token})
			payload = response.json()
			if response.status_code != 200 or payload.get('code') != 0:
				return failure(f'Xingchi session renewal failed (HTTP {response.status_code}); export a new session')
			session = payload.get('data')
			if (
				not isinstance(session, dict)
				or not isinstance(session.get('access_token'), str)
				or not session['access_token']
				or not isinstance(session.get('refresh_token'), str)
				or not session['refresh_token']
			):
				return failure('Xingchi renewal did not return a complete session')

			# The old refresh token is consumed; save its successor before any later request can fail.
			session_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
			temporary = path.with_suffix('.tmp')
			try:
				with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as stream:
					stream.write(cipher.encrypt(json.dumps(session).encode()))
				temporary.replace(path)
			finally:
				temporary.unlink(missing_ok=True)
			client.headers['Authorization'] = f'Bearer {session["access_token"]}'

			async def read(path):
				response = await client.get(path)
				payload = response.json()
				if response.status_code != 200 or payload.get('code') != 0 or not isinstance(payload.get('data'), dict):
					raise ValueError(f'Xingchi request failed (HTTP {response.status_code})')
				return payload['data']

			def balance(profile):
				quota = float(profile['balance'])
				return {'success': True, 'quota': quota, 'used_quota': 0, 'display': f'余额: ${quota:.2f}'}

			profile = await read('/api/v1/auth/me')
			if str(profile.get('id')) != str(account.api_user):
				return failure('Xingchi session does not match the configured api_user')
			before = balance(profile)
			status = await read('/api/v1/user/checkin')
			if status.get('enabled') is False:
				print(f'[SKIP] {account_name}: Xingchi disabled check-in')
				return None, None, None
			if status.get('enabled') is not True or not isinstance(status.get('claimed_today'), bool):
				return failure('Xingchi returned an invalid check-in status')
			if status['claimed_today']:
				print(f'[SUCCESS] {account_name}: Already checked in today (Asia/Shanghai)')
				return True, before, {**before, 'check_in_reward': 0}

			response = await client.post('/api/v1/user/checkin')
			payload = response.json()
			if response.status_code == 409 and payload.get('reason') == 'CHECKIN_ALREADY_CLAIMED':
				status = await read('/api/v1/user/checkin')
				if status.get('claimed_today') is not True:
					return failure('Xingchi could not confirm the concurrent check-in')
				reward = 0.0
				print(f'[SUCCESS] {account_name}: Already checked in today (Asia/Shanghai)')
			elif response.status_code == 200 and payload.get('code') == 0:
				claimed = payload.get('data')
				if (
					not isinstance(claimed, dict)
					or not isinstance(claimed.get('status'), dict)
					or claimed['status'].get('claimed_today') is not True
					or not isinstance(claimed.get('amount'), (int, float))
				):
					return failure('Xingchi did not confirm the check-in reward')
				reward = float(claimed['amount'])
				print(f'[SUCCESS] {account_name}: Check-in successful! Reward: +${reward:.2f}')
			else:
				return failure(f'Xingchi check-in failed (HTTP {response.status_code})')

			try:
				after = balance(await read('/api/v1/auth/me'))
				return True, before, {**after, 'check_in_reward': reward}
			except Exception as exc:
				print(f'[WARN] {account_name}: Post-check-in balance unavailable ({type(exc).__name__})')
				return True, before, None
	except Exception as exc:
		return failure(
			f'Xingchi request or session cache failed ({type(exc).__name__}); export a new session if renewal was interrupted'
		)
