import json
from types import SimpleNamespace
from typing import cast
from unittest.mock import ANY, AsyncMock, MagicMock
from urllib.parse import parse_qs, urlsplit

import pytest

import checkin
from utils.config import AccountConfig, AppConfig, load_accounts_config

DUMMY_ACCESS_TOKEN = 'test-only'


@pytest.fixture
def browser(monkeypatch):
	monkeypatch.delenv('PROVIDERS', raising=False)
	page = MagicMock(goto=AsyncMock(), evaluate=AsyncMock())
	context = MagicMock(new_page=AsyncMock(return_value=page), add_cookies=AsyncMock(), close=AsyncMock())
	monkeypatch.setattr(checkin, 'launch_login_context', AsyncMock(return_value=context))
	monkeypatch.setattr(checkin, 'prepare_browser_page', AsyncMock())
	monkeypatch.setattr(checkin, 'wait_for_waf_ready', AsyncMock())
	return page, context


def api_response(data=None, *, status=200, success=True):
	return {'status': status, 'payload': {'success': success, 'data': data}}


@pytest.mark.asyncio
async def test_disabled_anyrouter_skips_without_using_personal_token_or_notifying(browser, monkeypatch, capsys):
	page, context = browser
	page.evaluate.return_value = api_response({'checkin_enabled': False})
	monkeypatch.setenv('ANYROUTER_ACCOUNTS', json.dumps([{'access_token': DUMMY_ACCESS_TOKEN}]))
	monkeypatch.setattr(checkin, 'load_balance_hash', lambda: None)
	notify = MagicMock()
	monkeypatch.setattr(checkin.notify, 'push_message', notify)

	with pytest.raises(SystemExit) as exc:
		await checkin.main()

	assert exc.value.code == 0
	output = capsys.readouterr().out
	assert 'Success: 0/1' in output
	assert 'Skipped: 1/1' in output
	assert 'Failed: 0/1' in output
	notify.assert_not_called()
	page.evaluate.assert_awaited_once()
	assert page.evaluate.await_args.args[1]['path'] == '/api/status'
	assert page.evaluate.await_args.args[1]['token'] is None
	context.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_open_checkin_uses_scoped_token_on_the_new_endpoint(browser, monkeypatch, capsys):
	page, context = browser
	token = DUMMY_ACCESS_TOKEN
	monkeypatch.setenv('ANYROUTER_ACCOUNTS', json.dumps([{'access_token': token}]))
	accounts = load_accounts_config()
	assert accounts is not None
	page.evaluate.side_effect = [
		api_response({'checkin_enabled': True, 'turnstile_check': False}),
		api_response({'id': 123, 'quota': 500000}),
		api_response({'quota_awarded': 500000}),
		api_response({'id': 123, 'quota': 1000000}),
	]

	success, before, after = await checkin.check_in_account(accounts[0], 0, AppConfig.load_from_env())

	assert success is True
	assert before['quota'] == 1
	assert after['quota'] == 2
	requests = [call.args[1] for call in page.evaluate.await_args_list]
	assert [(arg['method'], arg['path'], arg['token']) for arg in requests] == [
		('GET', '/api/status', None),
		('GET', '/api/user/self', token),
		('POST', '/api/user/checkin', token),
		('GET', '/api/user/self', token),
	]
	assert token not in capsys.readouterr().out
	context.close.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize('cookies', [{'session': 'test-only-session'}, 'session=test-only-session'])
async def test_existing_session_uses_new_checkin_without_linuxdo(browser, monkeypatch, capsys, cookies):
	page, context = browser
	monkeypatch.delenv('LINUXDO_STORAGE_STATE', raising=False)
	monkeypatch.setenv('ANYROUTER_ACCOUNTS', json.dumps([{'cookies': cookies, 'api_user': '123'}]))
	accounts = load_accounts_config()
	assert accounts is not None
	page.evaluate.side_effect = [
		api_response({'checkin_enabled': True, 'turnstile_check': False}),
		api_response({'id': 123, 'quota': 500000}),
		api_response({'quota_awarded': 500000}),
		api_response({'id': 123, 'quota': 1000000}),
	]

	success, before, after = await checkin.check_in_account(accounts[0], 0, AppConfig.load_from_env())

	assert success is True
	assert before['quota'] == 1
	assert after['quota'] == 2
	context.add_cookies.assert_awaited_once_with(
		[{'name': 'session', 'value': 'test-only-session', 'url': 'https://anyrouter.top'}]
	)
	requests = [call.args[1] for call in page.evaluate.await_args_list]
	assert [(arg['method'], arg['path'], arg['token'], arg['apiUser']) for arg in requests] == [
		('GET', '/api/status', None, '123'),
		('GET', '/api/user/self', '', '123'),
		('POST', '/api/user/checkin', '', '123'),
		('GET', '/api/user/self', '', '123'),
	]
	assert all(arg['apiUserKey'] == 'new-api-user' for arg in requests)
	page.expect_response.assert_not_called()
	assert 'test-only-session' not in capsys.readouterr().out
	context.close.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
	'profile_response',
	[
		{'status': 401, 'payload': {'success': False, 'code': 'AUTH_UNAUTHORIZED'}},
		api_response({'id': 321}),
	],
)
@pytest.mark.parametrize('use_session', [False, True])
async def test_unverified_account_does_not_attempt_checkin(browser, profile_response, use_session):
	page, _ = browser
	account = AccountConfig(
		cookies={'session': 'test-only-session'} if use_session else None,
		api_user='123',
		access_token=None if use_session else DUMMY_ACCESS_TOKEN,
	)
	page.evaluate.side_effect = [api_response({'checkin_enabled': True}), profile_response]

	success, _, result = await checkin.check_in_account(account, 0, AppConfig.load_from_env())

	assert success is False
	assert result['success'] is False
	if profile_response['status'] == 401:
		assert 'code=AUTH_UNAUTHORIZED' in result['error']
	assert all(call.args[1]['method'] == 'GET' for call in page.evaluate.await_args_list)


@pytest.mark.asyncio
async def test_challenge_page_is_a_failure_instead_of_a_skip(browser):
	page, _ = browser
	page.evaluate.return_value = {'status': 200, 'payload': None}
	success, _, result = await checkin.check_in_account(
		AccountConfig(cookies=None, access_token=DUMMY_ACCESS_TOKEN), 0, AppConfig.load_from_env()
	)
	assert success is False
	assert '/api/status' in result['error']


@pytest.mark.asyncio
@pytest.mark.parametrize(
	('user_id', 'checked_in', 'checkin_enabled', 'success'),
	[
		(123, True, False, True),
		(123, None, False, False),
		(321, True, False, False),
		(123, None, True, True),
		(123, False, True, True),
		(321, None, True, False),
	],
)
async def test_linuxdo_login_requires_verified_account_and_reward(
	browser, monkeypatch, capsys, user_id, checked_in, checkin_enabled, success
):
	page, context = browser
	linuxdo_cookie = {'domain': 'connect.linux.do', 'name': 'session', 'value': 'fake-linuxdo-cookie'}
	monkeypatch.setenv('ANYROUTER_ACCOUNTS', json.dumps([{'api_user': '123'}]))
	monkeypatch.setenv(
		'LINUXDO_STORAGE_STATE',
		json.dumps(
			{'cookies': [linuxdo_cookie, {'domain': 'anyrouter.top', 'name': 'session', 'value': 'old-cookie'}]}
		),
	)
	accounts = load_accounts_config()
	assert accounts is not None
	page.evaluate.side_effect = [
		api_response({'checkin_enabled': checkin_enabled, 'linuxdo_oauth': True, 'linuxdo_client_id': 'example'}),
		api_response({'flow_token': 'fake-oauth-flow'}),
		api_response({'id': 123, 'quota': 500000}),
		api_response({'quota_awarded': 500000}),
		api_response({'id': 123, 'quota': 1000000}),
	]
	login = {'access_token': 'fake-login-token', 'user': {'id': user_id}}
	if checked_in is not None:
		login['checked_in'] = checked_in
	callback = SimpleNamespace(status=200, json=AsyncMock(return_value={'success': True, 'data': login}))
	page.expect_response.return_value.__aenter__.return_value = SimpleNamespace(
		value=AsyncMock(return_value=callback)()
	)

	result, _, details = await checkin.check_in_account(accounts[0], 0, AppConfig.load_from_env())

	assert result is success
	assert details['success'] is success
	cast(AsyncMock, checkin.launch_login_context).assert_awaited_once_with(
		ANY, use_proxy=False, storage_state={'cookies': [linuxdo_cookie], 'origins': []}
	)
	authorize_url = urlsplit(page.goto.await_args.args[0])
	assert authorize_url.hostname == 'connect.linux.do'
	assert parse_qs(authorize_url.query)['state'] == ['fake-oauth-flow']
	requests = [call.args[1] for call in page.evaluate.await_args_list]
	assert requests[1]['data'] == {'provider': 'linuxdo', 'intent': 'login'}
	expected_paths = ['/api/status', '/api/oauth/state']
	if user_id == 123:
		expected_paths.append('/api/user/self')
		if checkin_enabled:
			expected_paths.extend(['/api/user/checkin', '/api/user/self'])
			assert requests[3]['method'] == 'POST'
		assert requests[-1]['token'] == 'fake-login-token'
		output = capsys.readouterr().out
		assert 'login verified via /api/user/self' in output
		assert 'fake-login-token' not in output
		if not success:
			assert 'no check-in confirmation' in details['error']
	assert [arg['path'] for arg in requests] == expected_paths
	context.close.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize('token', [None, DUMMY_ACCESS_TOKEN])
async def test_interactive_checkin_does_not_attempt_login_or_post(browser, monkeypatch, token):
	page, context = browser
	page.evaluate.return_value = api_response({'checkin_enabled': True, 'turnstile_check': True})
	account = AccountConfig(cookies=None, api_user='123', access_token=token)
	monkeypatch.setenv(
		'LINUXDO_STORAGE_STATE',
		json.dumps({'cookies': [{'domain': 'linux.do', 'name': 'session', 'value': 'test-only'}]}),
	)
	success, _, result = await checkin.check_in_account(account, 0, AppConfig.load_from_env())
	assert success is False
	assert 'interactive verification' in result['error']
	page.evaluate.assert_awaited_once()
	page.expect_response.assert_not_called()
	context.close.assert_awaited_once()
