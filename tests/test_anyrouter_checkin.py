import json
from unittest.mock import AsyncMock, MagicMock

import pytest

import checkin
from utils.config import AccountConfig, AppConfig, load_accounts_config

DUMMY_ACCESS_TOKEN = 'test-only'


@pytest.fixture
def browser(monkeypatch):
	monkeypatch.delenv('PROVIDERS', raising=False)
	page = MagicMock(goto=AsyncMock(), evaluate=AsyncMock())
	context = MagicMock(new_page=AsyncMock(return_value=page), close=AsyncMock())
	monkeypatch.setattr(checkin, 'launch_login_context', AsyncMock(return_value=context))
	monkeypatch.setattr(checkin, 'prepare_browser_page', AsyncMock())
	monkeypatch.setattr(checkin, 'wait_for_waf_ready', AsyncMock())
	return page, context


def api_response(data=None, *, status=200, success=True):
	return {'status': status, 'payload': {'success': success, 'data': data}}


@pytest.mark.asyncio
async def test_disabled_anyrouter_skips_without_using_credentials_or_notifying(browser, monkeypatch, capsys):
	page, context = browser
	page.evaluate.return_value = api_response({'checkin_enabled': False})
	monkeypatch.setenv('ANYROUTER_ACCOUNTS', json.dumps([{'cookies': {'session': 'old-cookie'}, 'api_user': '123'}]))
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
@pytest.mark.parametrize('profile_response', [api_response(status=401, success=False), api_response({'id': 321})])
async def test_unverified_account_does_not_attempt_checkin(browser, profile_response):
	page, _ = browser
	account = AccountConfig(cookies=None, api_user='123', access_token=DUMMY_ACCESS_TOKEN)
	page.evaluate.side_effect = [api_response({'checkin_enabled': True}), profile_response]

	success, _, result = await checkin.check_in_account(account, 0, AppConfig.load_from_env())

	assert success is False
	assert result['success'] is False
	assert all(call.args[1]['method'] == 'GET' for call in page.evaluate.await_args_list)


@pytest.mark.asyncio
async def test_challenge_page_is_a_failure_instead_of_a_skip(browser):
	page, _ = browser
	page.evaluate.return_value = {'status': 200, 'payload': None}
	success, _, result = await checkin.check_in_account(
		AccountConfig(cookies={'session': 'old-cookie'}, api_user='123'), 0, AppConfig.load_from_env()
	)
	assert success is False
	assert '/api/status' in result['error']
