# GENERATED from ts/src/zeta.ts in the CCXT fork by sdk/scripts/sync-ccxt.py. Do not edit: change the TypeScript and run the script.
# mypy: ignore-errors
from ccxt.base.types import Entry
_Dict = dict[str, object]
_List = list[object]


class ImplicitAPI:
    public_get_v1_brokers = publicGetV1Brokers = Entry[_Dict | _List]('v1/brokers', ['public'], 'GET', {})
    public_get_v1_openapi_json = publicGetV1OpenapiJson = Entry[_Dict | _List]('v1/openapi.json', ['public'], 'GET', {})
    private_get_v1_me = privateGetV1Me = Entry[_Dict | _List]('v1/me', ['private'], 'GET', {})
    private_get_v1_accounts = privateGetV1Accounts = Entry[_Dict | _List]('v1/accounts', ['private'], 'GET', {})
    private_get_v1_accounts_id = privateGetV1AccountsId = Entry[_Dict | _List]('v1/accounts/{id}', ['private'], 'GET', {})
    private_get_v1_accounts_id_info = privateGetV1AccountsIdInfo = Entry[_Dict | _List]('v1/accounts/{id}/info', ['private'], 'GET', {})
    private_get_v1_accounts_id_positions = privateGetV1AccountsIdPositions = Entry[_Dict | _List]('v1/accounts/{id}/positions', ['private'], 'GET', {})
    private_get_v1_accounts_id_orders = privateGetV1AccountsIdOrders = Entry[_Dict | _List]('v1/accounts/{id}/orders', ['private'], 'GET', {})
    private_get_v1_accounts_id_orders_orderid = privateGetV1AccountsIdOrdersOrderId = Entry[_Dict | _List]('v1/accounts/{id}/orders/{orderId}', ['private'], 'GET', {})
    private_get_v1_accounts_id_quotes = privateGetV1AccountsIdQuotes = Entry[_Dict | _List]('v1/accounts/{id}/quotes', ['private'], 'GET', {})
    private_get_v1_accounts_id_candles = privateGetV1AccountsIdCandles = Entry[_Dict | _List]('v1/accounts/{id}/candles', ['private'], 'GET', {})
    private_get_v1_accounts_id_symbols = privateGetV1AccountsIdSymbols = Entry[_Dict | _List]('v1/accounts/{id}/symbols', ['private'], 'GET', {})
    private_get_v1_accounts_id_history_deals = privateGetV1AccountsIdHistoryDeals = Entry[_Dict | _List]('v1/accounts/{id}/history/deals', ['private'], 'GET', {})
    private_get_v1_accounts_id_stats = privateGetV1AccountsIdStats = Entry[_Dict | _List]('v1/accounts/{id}/stats', ['private'], 'GET', {})
    private_post_v1_accounts = privatePostV1Accounts = Entry[_Dict | _List]('v1/accounts', ['private'], 'POST', {})
    private_post_v1_accounts_id_orders = privatePostV1AccountsIdOrders = Entry[_Dict | _List]('v1/accounts/{id}/orders', ['private'], 'POST', {})
    private_post_v1_accounts_id_positions_ticket_close = privatePostV1AccountsIdPositionsTicketClose = Entry[_Dict | _List]('v1/accounts/{id}/positions/{ticket}/close', ['private'], 'POST', {})
    private_post_v1_accounts_id_sleep = privatePostV1AccountsIdSleep = Entry[_Dict | _List]('v1/accounts/{id}/sleep', ['private'], 'POST', {})
    private_patch_v1_accounts_id_positions_ticket = privatePatchV1AccountsIdPositionsTicket = Entry[_Dict | _List]('v1/accounts/{id}/positions/{ticket}', ['private'], 'PATCH', {})
    private_patch_v1_accounts_id_orders_ticket = privatePatchV1AccountsIdOrdersTicket = Entry[_Dict | _List]('v1/accounts/{id}/orders/{ticket}', ['private'], 'PATCH', {})
    private_patch_v1_accounts_id_credentials = privatePatchV1AccountsIdCredentials = Entry[_Dict | _List]('v1/accounts/{id}/credentials', ['private'], 'PATCH', {})
    private_delete_v1_accounts_id = privateDeleteV1AccountsId = Entry[_Dict | _List]('v1/accounts/{id}', ['private'], 'DELETE', {})
    private_delete_v1_accounts_id_orders_ticket = privateDeleteV1AccountsIdOrdersTicket = Entry[_Dict | _List]('v1/accounts/{id}/orders/{ticket}', ['private'], 'DELETE', {})
