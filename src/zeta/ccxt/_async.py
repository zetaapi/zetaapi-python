# GENERATED from ts/src/zeta.ts in the CCXT fork by sdk/scripts/sync-ccxt.py. Do not edit: change the TypeScript and run the script.
# mypy: ignore-errors
from ccxt.async_support.base.exchange import Exchange
from ._abstract import ImplicitAPI
from ccxt.base.types import Account, Balances, Bool, Int, Leverage, Market, Num, Order, OrderSide, OrderType, Position, Str, Strings, Ticker, Tickers, Trade
from ccxt.base.errors import AuthenticationError
from ccxt.base.errors import PermissionDenied
from ccxt.base.errors import AccountSuspended
from ccxt.base.errors import InvalidOrder
from ccxt.base.errors import BadRequest
from ccxt.base.errors import BadSymbol
from ccxt.base.errors import OrderNotFound
from ccxt.base.errors import InsufficientFunds
from ccxt.base.errors import MarketClosed
from ccxt.base.errors import RateLimitExceeded
from ccxt.base.errors import ExchangeNotAvailable
from ccxt.base.errors import RequestTimeout
from ccxt.base.errors import ArgumentsRequired
from ccxt.base.errors import NotSupported
from ccxt.base.errors import ExchangeError
from ccxt.base.decimal_to_precision import TICK_SIZE


class zeta(Exchange, ImplicitAPI):

    def describe(self) -> dict:
        return self.deep_extend(super(zeta, self).describe(), {
            'id': 'zeta',
            'name': 'Zeta API',
            'countries': ['US'],
            'version': 'v1',
            'rateLimit': 50,
            'timeout': 60000,
            'certified': False,
            'pro': False,
            'has': {
                'CORS': None,
                'spot': False,
                'margin': False,
                'swap': True,
                'future': False,
                'option': False,
                'addMargin': False,
                'cancelAllOrders': True,
                'cancelOrder': True,
                'closeAllPositions': True,
                'closePosition': True,
                'createOrder': True,
                'createOrderWithTakeProfitAndStopLoss': True,
                'createStopOrder': True,
                'createTriggerOrder': True,
                'editOrder': True,
                'fetchAccounts': True,
                'fetchBalance': True,
                'fetchBidsAsks': True,
                'fetchClosedOrders': False,
                'fetchCurrencies': False,
                'fetchDepositAddress': False,
                'fetchDeposits': False,
                'fetchFundingHistory': False,
                'fetchFundingRate': False,
                'fetchFundingRateHistory': False,
                'fetchFundingRates': False,
                'fetchLeverage': True,
                'fetchMarkets': True,
                'fetchMyTrades': True,
                'fetchOHLCV': True,
                'fetchOpenOrders': True,
                'fetchOrder': True,
                'fetchOrderBook': False,
                'fetchOrders': False,
                'fetchPosition': True,
                'fetchPositions': True,
                'fetchPositionsForSymbol': True,
                'fetchTicker': True,
                'fetchTickers': True,
                'fetchTime': False,
                'fetchTrades': False,
                'fetchTradingFee': False,
                'fetchTradingFees': False,
                'fetchWithdrawals': False,
                'setLeverage': False,
                'setMarginMode': False,
                'transfer': False,
                'withdraw': False,
            },
            'timeframes': {
                '1m': 'M1',
                '5m': 'M5',
                '15m': 'M15',
                '30m': 'M30',
                '1h': 'H1',
                '4h': 'H4',
                '1d': 'D1',
                '1w': 'W1',
                '1M': 'MN1',
            },
            'urls': {
                'logo': 'https://zetaapi.cloud/favicon.svg',
                'api': {
                    'public': 'https://zetaapi.cloud',
                    'private': 'https://zetaapi.cloud',
                },
                'www': 'https://zetaapi.cloud',
                'doc': ['https://zetaapi.cloud/docs', 'https://zetaapi.cloud/v1/openapi.json'],
                'fees': 'https://zetaapi.cloud/pricing',
            },
            'api': {
                'public': {
                    'get': ['v1/brokers', 'v1/openapi.json'],
                },
                'private': {
                    'get': [
                        'v1/me',
                        'v1/accounts',
                        'v1/accounts/{id}',
                        'v1/accounts/{id}/info',
                        'v1/accounts/{id}/positions',
                        'v1/accounts/{id}/orders',
                        'v1/accounts/{id}/orders/{orderId}',
                        'v1/accounts/{id}/quotes',
                        'v1/accounts/{id}/candles',
                        'v1/accounts/{id}/symbols',
                        'v1/accounts/{id}/history/deals',
                        'v1/accounts/{id}/stats',
                    ],
                    'post': [
                        'v1/accounts',
                        'v1/accounts/{id}/orders',
                        'v1/accounts/{id}/positions/{ticket}/close',
                        'v1/accounts/{id}/sleep',
                    ],
                    'patch': [
                        'v1/accounts/{id}/positions/{ticket}',
                        'v1/accounts/{id}/orders/{ticket}',
                        'v1/accounts/{id}/credentials',
                    ],
                    'delete': ['v1/accounts/{id}', 'v1/accounts/{id}/orders/{ticket}'],
                },
            },
            'requiredCredentials': {
                'apiKey': True,
                'secret': False,
                'uid': False,
            },
            'precisionMode': TICK_SIZE,
            'options': {
                'accountId': None,
                'defaultType': 'swap',
                'quotesPerRequest': 20,
            },
            'exceptions': {
                'exact': {
                    'unauthorized': AuthenticationError,
                    'read_only_key': PermissionDenied,
                    'read_only_account': PermissionDenied,
                    'live_trading_not_allowed': PermissionDenied,
                    'risk_limit_breached': PermissionDenied,
                    'email_not_verified': PermissionDenied,
                    'account_suspended': AccountSuspended,
                    'volume_limit_exceeded': InvalidOrder,
                    'validation_failed': BadRequest,
                    'idempotency_key_required': BadRequest,
                    'invalid_idempotency_key': BadRequest,
                    'idempotency_key_reused': BadRequest,
                    'not_found': BadRequest,
                    'symbol_not_found': BadSymbol,
                    'position_not_found': OrderNotFound,
                    'order_not_found': OrderNotFound,
                    'invalid_ticket': OrderNotFound,
                    'insufficient_margin': InsufficientFunds,
                    'no_money': InsufficientFunds,
                    'market_closed': MarketClosed,
                    'invalid_volume': InvalidOrder,
                    'invalid_price': InvalidOrder,
                    'invalid_stops': InvalidOrder,
                    'invalid_expiration': InvalidOrder,
                    'invalid_request': InvalidOrder,
                    'trading_disabled': InvalidOrder,
                    'close_only': InvalidOrder,
                    'long_only': InvalidOrder,
                    'short_only': InvalidOrder,
                    'fifo_rule': InvalidOrder,
                    'no_changes': InvalidOrder,
                    'price_moved': InvalidOrder,
                    'rejected_by_broker': InvalidOrder,
                    'rate_limited': RateLimitExceeded,
                    'busy': ExchangeNotAvailable,
                    'too_many_requests': ExchangeNotAvailable,
                    'account_not_connected': ExchangeNotAvailable,
                    'snapshot_pending': ExchangeNotAvailable,
                    'broker_error': ExchangeNotAvailable,
                    'unavailable': ExchangeNotAvailable,
                    'broker_timeout': RequestTimeout,
                },
            },
        })

    async def get_account_id(self, params: dict = {}) -> str:
        """
        the Zeta account in use: params.accountId, options['accountId'] or the uid credential. A key with exactly one account needs none of them
        :param dict [params]: extra parameters
        :param str [params.accountId]: the Zeta account id
        :returns str: the account id
        """
        accountId = self.safe_string(params, 'accountId')
        if accountId is None:
            accountId = self.safe_string(self.options, 'accountId')
        if accountId is None:
            accountId = self.uid
        if accountId is not None:
            return accountId
        response = await self.privateGetV1Accounts()
        accounts = self.safe_list(response, 'data', [])
        accountsLength = len(accounts)
        if accountsLength != 1:
            raise ArgumentsRequired(self.id + ' this key has ' + str(accountsLength) + ' accounts, set the uid credential (or options["accountId"]) to the account to use, fetchAccounts() lists them')
        onlyAccountId = self.safe_string(accounts[0], 'id')
        self.options['accountId'] = onlyAccountId
        return onlyAccountId

    async def fetch_accounts(self, params: dict = {}) -> list[Account]:
        """
        fetch all the MetaTrader accounts of the API key

        https://zetaapi.cloud/docs/api#accounts

        :param dict [params]: extra parameters specific to the exchange API endpoint
        :returns dict: a dictionary of `account structures <https://docs.ccxt.com/#/?id=account-structure>` indexed by the account type
        """
        response = await self.privateGetV1Accounts(params)
        #
        #     {
        #         "data": [
        #             {
        #                 "id": "9631d97f-39e9-4cdb-8869-bd93666f23d3",
        #                 "externalRef": null,
        #                 "platform": "mt5",
        #                 "server": "Exness-MT5Trial10",
        #                 "status": "connected",
        #                 "statusReason": null,
        #                 "isDemo": true,
        #                 "readOnly": false,
        #                 "createdAt": "2026-12-27T00:13:35.492Z",
        #                 "updatedAt": "2026-12-27T00:14:00.728Z"
        #             }
        #         ]
        #     }
        #
        data = self.safe_list(response, 'data', [])
        result = []
        for i in range(0, len(data)):
            account = data[i]
            result.append({
                'id': self.safe_string(account, 'id'),
                'type': self.safe_string(account, 'platform'),
                'code': None,
                'info': account,
            })
        return result

    async def fetch_balance(self, params: dict = {}) -> Balances:
        """
        query for balance and get the amount of funds available for trading or funds locked in positions

        https://zetaapi.cloud/docs/api#account-data

        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns dict: a `balance structure <https://docs.ccxt.com/#/?id=balance-structure>`
        """
        accountId = await self.get_account_id(params)
        request = {
            'id': accountId,
        }
        response = await self.privateGetV1AccountsIdInfo(self.extend(request, self.omit(params, 'accountId')))
        #
        #     {
        #         "asOf": "2026-12-27T00:14:02.766Z",
        #         "stale": false,
        #         "data": {
        #             "balance": 492.64,
        #             "equity": 492.64,
        #             "margin": 0,
        #             "freeMargin": 492.64,
        #             "marginLevel": 0,
        #             "profit": 0,
        #             "leverage": 2000,
        #             "currency": "USD",
        #             "isDemo": true
        #         }
        #     }
        #
        data = self.safe_dict(response, 'data', {})
        code = self.safe_currency_code(self.safe_string(data, 'currency'))
        timestamp = self.parse8601(self.safe_string(response, 'asOf'))
        result = {
            'info': response,
            'timestamp': timestamp,
            'datetime': self.iso8601(timestamp),
        }
        account = self.account()
        account['free'] = self.safe_string(data, 'freeMargin')
        account['used'] = self.safe_string(data, 'margin')
        account['total'] = self.safe_string(data, 'equity')
        result[code] = account
        return self.safe_balance(result)

    async def fetch_leverage(self, symbol: str, params: dict = {}) -> Leverage:
        """
        fetch the set leverage of the account, MetaTrader has one leverage for the whole account

        https://zetaapi.cloud/docs/api#account-data

        :param str symbol: unified market symbol
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns dict: a `leverage structure <https://docs.ccxt.com/#/?id=leverage-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        market = self.market(symbol)
        accountId = await self.get_account_id(params)
        request = {
            'id': accountId,
        }
        response = await self.privateGetV1AccountsIdInfo(self.extend(request, self.omit(params, 'accountId')))
        data = self.safe_dict(response, 'data', {})
        leverage = self.safe_integer(data, 'leverage')
        return {
            'info': response,
            'symbol': market['symbol'],
            'marginMode': 'cross',
            'longLeverage': leverage,
            'shortLeverage': leverage,
        }

    async def fetch_markets(self, params: dict = {}) -> list[Market]:
        """
        retrieves data on all markets of the account's broker

        https://zetaapi.cloud/docs/api#account-data

        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns dict[]: an array of objects representing market data
        """
        accountId = await self.get_account_id(params)
        request = {
            'id': accountId,
        }
        response = await self.privateGetV1AccountsIdSymbols(self.extend(request, self.omit(params, 'accountId')))
        #
        #     {
        #         "data": [
        #             {
        #                 "symbol": "EURUSD",
        #                 "brokerSymbol": "EURUSDm",
        #                 "description": "Euro vs US Dollar",
        #                 "digits": 5,
        #                 "point": 0.00001,
        #                 "contractSize": 100000,
        #                 "volumeMin": 0.01,
        #                 "volumeMax": 200,
        #                 "volumeStep": 0.01,
        #                 "stopsLevel": 0,
        #                 "tradable": true,
        #                 "currencyBase": "EUR",
        #                 "currencyProfit": "USD"
        #             }
        #         ]
        #     }
        #
        data = self.safe_list(response, 'data', [])
        # a broker can list one instrument several times (EURUSD, EURUSDm, EURUSD.pro) and Zeta names
        # them all EURUSD; it trades the tradable one with the usual suffix of the account, so that
        # row is the market
        suffixCounts = {}
        for i in range(0, len(data)):
            row = data[i]
            if self.safe_bool(row, 'tradable', False):
                suffix = self.symbol_suffix(row)
                suffixCounts[suffix] = (self.safe_integer(suffixCounts, suffix, 0) + 1)
        preferredSuffix = ''
        preferredCount = 0
        suffixes = list(suffixCounts.keys())
        for i in range(0, len(suffixes)):
            suffixCount = self.safe_integer(suffixCounts, suffixes[i], 0)
            if suffixCount > preferredCount:
                preferredCount = suffixCount
                preferredSuffix = suffixes[i]
        chosen = {}
        ids = []
        for i in range(0, len(data)):
            row = data[i]
            rowId = self.safe_string(row, 'symbol')
            profitCurrency = self.safe_string(row, 'currencyProfit', '')
            if (rowId is None) or (profitCurrency == ''):
                continue
            existing = self.safe_dict(chosen, rowId)
            if existing is None:
                chosen[rowId] = row
                ids.append(rowId)
            elif self.symbol_rank(row, preferredSuffix) < self.symbol_rank(existing, preferredSuffix):
                chosen[rowId] = row
        result = []
        seen = {}
        for i in range(0, len(ids)):
            row = chosen[ids[i]]
            parsed = self.parse_market_named(row, False)
            if self.safe_bool(seen, parsed['symbol'], False):
                # two instruments would share a unified symbol, the later one keeps its MetaTrader name
                parsed = self.parse_market_named(row, True)
            if self.safe_bool(seen, parsed['symbol'], False):
                # and when that name is taken too, the name the broker gives it
                parsed = self.parse_market_named(row, True, self.safe_string(row, 'brokerSymbol'))
            if self.safe_bool(seen, parsed['symbol'], False):
                continue
            seen[parsed['symbol']] = True
            result.append(parsed)
        return result

    def symbol_suffix(self, row: dict) -> str:
        name = self.safe_string(row, 'symbol', '')
        brokerName = self.safe_string(row, 'brokerSymbol', name)
        nameLength = len(name)
        if brokerName[0:nameLength] == name:
            return brokerName[nameLength:]
        return ''

    def symbol_rank(self, row: dict, preferredSuffix: str) -> float:
        brokerName = self.safe_string(row, 'brokerSymbol', '')
        rank = len(brokerName)
        if not self.safe_bool(row, 'tradable', False):
            rank = (rank + 10000)
        if self.symbol_suffix(row) != preferredSuffix:
            rank = (rank + 1000)
        return rank

    def parse_market(self, market: dict) -> Market:
        return self.parse_market_named(market, False)

    def parse_market_named(self, market: dict, plainName: bool = False, baseName: Str = None) -> Market:
        id = self.safe_string(market, 'symbol')
        baseId = self.safe_string(market, 'currencyBase', '')
        quoteId = self.safe_string(market, 'currencyProfit', '')
        # EURUSD is the pair EUR/USD and DOGEUSD the pair DOGE/USD, an index or a share (US30, AAPL)
        # is named by the instrument
        base = id
        marketBaseId = id
        if baseName is not None:
            base = baseName
        if not plainName:
            upperId = id.upper()
            upperQuote = quoteId.upper()
            pair = baseId + quoteId
            cut = len(id) - len(quoteId)
            if (baseId != '') and (upperId == pair.upper()):
                base = self.safe_currency_code(baseId)
                marketBaseId = baseId
            elif (cut >= 2) and (upperQuote != '') and (upperId[cut:] == upperQuote):
                marketBaseId = id[0:cut]
                base = self.safe_currency_code(marketBaseId)
        quote = self.safe_currency_code(quoteId)
        return self.safe_market_structure({
            'id': id,
            'symbol': base + '/' + quote + ':' + quote,
            'base': base,
            'quote': quote,
            'settle': quote,
            'baseId': marketBaseId,
            'quoteId': quoteId,
            'settleId': quoteId,
            'type': 'swap',
            'spot': False,
            'margin': False,
            'swap': True,
            'future': False,
            'option': False,
            'active': self.safe_bool(market, 'tradable'),
            'contract': True,
            'linear': True,
            'inverse': False,
            'contractSize': self.safe_number(market, 'contractSize'),
            'expiry': None,
            'expiryDatetime': None,
            'strike': None,
            'optionType': None,
            'precision': {
                'amount': self.safe_number(market, 'volumeStep'),
                'price': self.safe_number(market, 'point'),
            },
            'limits': {
                'leverage': {
                    'min': None,
                    'max': None,
                },
                'amount': {
                    'min': self.safe_number(market, 'volumeMin'),
                    'max': self.safe_number(market, 'volumeMax'),
                },
                'price': {
                    'min': None,
                    'max': None,
                },
                'cost': {
                    'min': None,
                    'max': None,
                },
            },
            'created': None,
            'info': market,
        })

    async def fetch_ticker(self, symbol: str, params: dict = {}) -> Ticker:
        """
        fetches the current bid and ask of a market

        https://zetaapi.cloud/docs/api#account-data

        :param str symbol: unified symbol of the market to fetch the ticker for
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns dict: a `ticker structure <https://docs.ccxt.com/#/?id=ticker-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        market = self.market(symbol)
        accountId = await self.get_account_id(params)
        request = {
            'id': accountId,
            'symbols': market['id'],
        }
        response = await self.privateGetV1AccountsIdQuotes(self.extend(request, self.omit(params, 'accountId')))
        #
        #     {
        #         "data": [
        #             {
        #                 "symbol": "EURUSD",
        #                 "brokerSymbol": "EURUSDm",
        #                 "bid": 1.0702,
        #                 "ask": 1.0707,
        #                 "spread": 50,
        #                 "time": "2026-12-24T21:58:58.126Z"
        #             }
        #         ]
        #     }
        #
        data = self.safe_list(response, 'data', [])
        first = self.safe_dict(data, 0, {})
        return self.parse_ticker(first, market)

    async def fetch_tickers(self, symbols: Strings = None, params: dict = {}) -> Tickers:
        """
        fetches the current bid and ask of several markets, MetaTrader has no price list of everything so symbols is required

        https://zetaapi.cloud/docs/api#account-data

        :param str[] symbols: unified symbols of the markets to fetch the ticker for
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns dict: a dictionary of `ticker structures <https://docs.ccxt.com/#/?id=ticker-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        if symbols is None:
            raise ArgumentsRequired(self.id + ' fetchTickers() requires a symbols argument')
        symbolsNormalized = self.market_symbols(symbols)
        ids = self.market_ids(symbolsNormalized)
        idsLength = len(ids)
        if idsLength == 0:
            raise ArgumentsRequired(self.id + ' fetchTickers() requires a symbols argument')
        accountId = await self.get_account_id(params)
        query = self.omit(params, 'accountId')
        size = self.safe_integer(self.options, 'quotesPerRequest', 20)
        tickers = []
        chunk = []
        for i in range(0, idsLength):
            chunk.append(ids[i])
            chunkLength = len(chunk)
            if (chunkLength == size) or (i == idsLength - 1):
                request = {
                    'id': accountId,
                    'symbols': ','.join(chunk),
                }
                response = await self.privateGetV1AccountsIdQuotes(self.extend(request, query))
                data = self.safe_list(response, 'data', [])
                tickers = (tickers + data)
                chunk = []
        return self.parse_tickers(tickers, symbolsNormalized)

    async def fetch_bids_asks(self, symbols: Strings = None, params: dict = {}) -> Tickers:
        """
        fetches the bid and ask price and volume for multiple markets

        https://zetaapi.cloud/docs/api#account-data

        :param str[] symbols: unified symbols of the markets to fetch the bids and asks for
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :returns dict: a dictionary of `ticker structures <https://docs.ccxt.com/#/?id=ticker-structure>`
        """
        return await self.fetch_tickers(symbols, params)

    def parse_ticker(self, ticker: dict, market: Market = None) -> Ticker:
        marketId = self.safe_string(ticker, 'symbol')
        marketResolved = self.safe_market(marketId, market)
        timestamp = self.parse8601(self.safe_string(ticker, 'time'))
        return self.safe_ticker({
            'symbol': marketResolved['symbol'],
            'timestamp': timestamp,
            'datetime': self.iso8601(timestamp),
            'high': None,
            'low': None,
            'bid': self.safe_string(ticker, 'bid'),
            'bidVolume': None,
            'ask': self.safe_string(ticker, 'ask'),
            'askVolume': None,
            'vwap': None,
            'open': None,
            'close': None,
            'last': None,
            'previousClose': None,
            'change': None,
            'percentage': None,
            'average': None,
            'baseVolume': None,
            'quoteVolume': None,
            'info': ticker,
        }, marketResolved)

    async def fetch_ohlcv(self, symbol: str, timeframe: str = '1m', since: Int = None, limit: Int = None, params: dict = {}) -> list[list]:
        """
        fetches historical candlestick data containing the open, high, low, and close price, and the volume of a market

        https://zetaapi.cloud/docs/api#account-data

        :param str symbol: unified symbol of the market to fetch OHLCV data for
        :param str timeframe: the length of time each candle represents
        :param int [since]: timestamp in ms of the earliest candle to fetch
        :param int [limit]: the maximum amount of candles to fetch, 1000 at most
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param int [params.until]: timestamp in ms of the latest candle to fetch
        :param str [params.accountId]: the Zeta account id
        :returns int[][]: A list of candles ordered as timestamp, open, high, low, close, volume
        """
        if self.markets is None:
            await self.load_markets()
        market = self.market(symbol)
        accountId = await self.get_account_id(params)
        until = self.safe_integer(params, 'until')
        query = self.omit(params, ['accountId', 'until'])
        request = {
            'id': accountId,
            'symbol': market['id'],
            'timeframe': self.safe_string(self.timeframes, timeframe, timeframe),
        }
        count = 500
        if limit is not None:
            count = min(limit, 1000)
            request['limit'] = count
        if since is None:
            if until is not None:
                request['to'] = self.iso8601(until)
            latest = await self.privateGetV1AccountsIdCandles(self.extend(request, query))
            latestData = self.safe_list(latest, 'data', [])
            return self.parse_ohlcvs(latestData, market, timeframe, since, limit)
        # the API answers the latest candles of a range, so the first candles from since are asked
        # for as a range of that many candles
        duration = self.parse_timeframe(timeframe) * 1000
        span = count * duration
        cap = self.milliseconds()
        if until is not None:
            cap = until
        rangeEnd = min(cap, ((since + span)) - 1)
        request['from'] = self.iso8601(since)
        request['to'] = self.iso8601(rangeEnd)
        request['limit'] = count
        response = await self.privateGetV1AccountsIdCandles(self.extend(request, query))
        #
        #     {
        #         "symbol": "BTCUSD",
        #         "brokerSymbol": "BTCUSDm",
        #         "timeframe": "M5",
        #         "truncated": false,
        #         "data": [
        #             {
        #                 "time": "2026-12-27T00:00:00.000Z",
        #                 "open": 49304.03,
        #                 "high": 49329.41,
        #                 "low": 49260.97,
        #                 "close": 49260.97,
        #                 "tickVolume": 395,
        #                 "spread": 640,
        #                 "volume": 0
        #             }
        #         ]
        #     }
        #
        data = self.safe_list(response, 'data', [])
        # a market that was closed in that range (a weekend, a night) answers fewer candles than
        # exist after since: look further ahead
        dataLength = len(data)
        multiplier = 2
        shortest = 21600000  # six hours, then three days, twelve days, forty-eight days
        tries = 0
        while (dataLength < count) and (rangeEnd < cap) and (tries < 6):
            tries = tries + 1
            width = max(span * multiplier, shortest)
            widerEnd = min(cap, ((since + width)) - 1)
            # a wider range answers its latest 1000 candles: page back to since
            collected = []
            pageEnd = widerEnd
            complete = False
            pages = 0
            while not complete and (pages < 8):
                pages = pages + 1
                request['to'] = self.iso8601(pageEnd)
                request['limit'] = 1000
                wider = await self.privateGetV1AccountsIdCandles(self.extend(request, query))
                rows = self.safe_list(wider, 'data', [])
                collected = (rows + collected)
                earliest = self.parse8601(self.safe_string(self.safe_dict(rows, 0, {}), 'time'))
                if not self.safe_bool(wider, 'truncated', False) or (earliest is None):
                    complete = True
                else:
                    pageEnd = ((earliest + (-1)))
            if not complete:
                # more candles than eight pages hold: the answer so far stands
                break
            data = collected
            dataLength = len(data)
            rangeEnd = widerEnd
            multiplier = multiplier * 2
            shortest = shortest * (12 if (tries == 1) else 4)
        return self.parse_ohlcvs(data, market, timeframe, since, count)

    def parse_ohlcv(self, ohlcv: dict, market: Market = None) -> list:
        # brokers report traded volume for exchange instruments only, the tick count otherwise
        volume = self.safe_number(ohlcv, 'volume')
        if (volume is None) or (volume == 0):
            volume = self.safe_number(ohlcv, 'tickVolume')
        return [
            self.parse8601(self.safe_string(ohlcv, 'time')),
            self.safe_number(ohlcv, 'open'),
            self.safe_number(ohlcv, 'high'),
            self.safe_number(ohlcv, 'low'),
            self.safe_number(ohlcv, 'close'),
            volume,
        ]

    async def create_order(self, symbol: str, type: OrderType, side: OrderSide, amount: float, price: Num = None, params: dict = {}) -> Order:
        """
        create a trade order, the amount is in lots

        https://zetaapi.cloud/docs/api#trading

        :param str symbol: unified symbol of the market to create an order in
        :param str type: 'market' or 'limit', a market order with a triggerPrice is a stop order
        :param str side: 'buy' or 'sell'
        :param float amount: how many lots to trade
        :param float [price]: the price of a limit order
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param float [params.triggerPrice]: the price at which a stop order becomes a market order
        :param dict [params.stopLoss]: *stopLoss object in params* containing the triggerPrice of the stop loss attached to the position
        :param dict [params.takeProfit]: *takeProfit object in params* containing the triggerPrice of the take profit attached to the position
        :param str [params.clientOrderId]: your own label, kept by Zeta and returned with the order
        :param str [params.comment]: the MetaTrader order comment, at most 31 characters
        :param int [params.deviation]: the largest slippage of a market order in points
        :param str [params.idempotencyKey]: 8 characters or more; after a timeout send the order again with the same key and it never trades twice. Without it every call gets a new key, so set it when you retry yourself
        :param str [params.accountId]: the Zeta account id
        :returns dict: an `order structure <https://docs.ccxt.com/#/?id=order-structure>`; status 'open' with the Zeta id as id means the broker has not answered yet, fetchOrder (id) tells
        """
        if self.markets is None:
            await self.load_markets()
        market = self.market(symbol)
        accountId = await self.get_account_id(params)
        triggerPrice = self.safe_number_2(params, 'triggerPrice', 'stopPrice')
        stopLoss = self.safe_dict(params, 'stopLoss')
        takeProfit = self.safe_dict(params, 'takeProfit')
        clientOrderId = self.safe_string(params, 'clientOrderId')
        idempotencyKey = self.safe_string(params, 'idempotencyKey', self.uuid())
        query = self.omit(params, [
            'accountId',
            'triggerPrice',
            'stopPrice',
            'stopLoss',
            'takeProfit',
            'clientOrderId',
            'idempotencyKey',
        ])
        request = {
            'id': accountId,
            'idempotencyKey': idempotencyKey,
            'symbol': market['id'],
            'side': side,
            'type': type,
            'volume': self.parse_to_numeric(self.amount_to_precision(market['symbol'], amount)),
        }
        if (type == 'market') and (triggerPrice is not None):
            request['type'] = 'stop'
            request['price'] = self.parse_to_numeric(self.price_to_precision(market['symbol'], triggerPrice))
        elif type == 'limit':
            if triggerPrice is not None:
                raise NotSupported(self.id + ' createOrder() does not support stop-limit orders, use a market order with a triggerPrice for a stop order')
            if price is None:
                raise ArgumentsRequired(self.id + ' createOrder() requires a price argument for a limit order')
            request['price'] = self.parse_to_numeric(self.price_to_precision(market['symbol'], price))
        elif type != 'market':
            raise InvalidOrder(self.id + ' createOrder() supports market and limit orders and market orders with a triggerPrice')
        if stopLoss is not None:
            stopLossPrice = self.safe_number_2(stopLoss, 'triggerPrice', 'price')
            request['sl'] = self.parse_to_numeric(self.price_to_precision(market['symbol'], stopLossPrice))
        if takeProfit is not None:
            takeProfitPrice = self.safe_number_2(takeProfit, 'triggerPrice', 'price')
            request['tp'] = self.parse_to_numeric(self.price_to_precision(market['symbol'], takeProfitPrice))
        if clientOrderId is not None:
            request['clientRef'] = clientOrderId
        response = await self.privatePostV1AccountsIdOrders(self.extend(request, query))
        #
        #     {
        #         "id": "0b6f5f0e-6d0f-4d0c-a4c5-3f3a5f0f7a11",
        #         "action": "place",
        #         "status": "filled",
        #         "symbol": "EURUSD",
        #         "brokerSymbol": "EURUSDm",
        #         "side": "buy",
        #         "type": "market",
        #         "volume": 0.01,
        #         "position": 123456789,
        #         "order": 123456789,
        #         "deal": 98765432,
        #         "fillPrice": 1.10566,
        #         "filledVolume": 0.01,
        #         "sl": 1.095,
        #         "tp": 1.115,
        #         "retcode": 10009,
        #         "error": null,
        #         "clientRef": "my-signal-42",
        #         "comment": "IB 12345",
        #         "magic": "4987253541738926626",
        #         "createdAt": "2026-12-27T00:32:20.120Z",
        #         "updatedAt": "2026-12-27T00:32:20.611Z"
        #     }
        #
        return self.parse_order(response, market)

    async def edit_order(self, id: str, symbol: str, type: OrderType, side: OrderSide, amount: Num = None, price: Num = None, params: dict = {}) -> Order:
        """
        change the price, stop loss or take profit of a pending order, MetaTrader cannot change its size

        https://zetaapi.cloud/docs/api#trading

        :param str id: order id
        :param str symbol: unified symbol of the market the order is in
        :param str [type]: not used
        :param str [side]: not used
        :param float [amount]: not used
        :param float [price]: the new price of the order
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param float [params.triggerPrice]: the new price of a stop order
        :param dict [params.stopLoss]: *stopLoss object in params* containing the new triggerPrice
        :param dict [params.takeProfit]: *takeProfit object in params* containing the new triggerPrice
        :param str [params.accountId]: the Zeta account id
        :returns dict: an `order structure <https://docs.ccxt.com/#/?id=order-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        market = self.market(symbol)
        accountId = await self.get_account_id(params)
        triggerPrice = self.safe_number_2(params, 'triggerPrice', 'stopPrice')
        stopLoss = self.safe_dict(params, 'stopLoss')
        takeProfit = self.safe_dict(params, 'takeProfit')
        query = self.omit(params, ['accountId', 'triggerPrice', 'stopPrice', 'stopLoss', 'takeProfit'])
        request = {
            'id': accountId,
            'ticket': id,
        }
        newPrice = price
        if triggerPrice is not None:
            newPrice = triggerPrice
        if newPrice is not None:
            request['price'] = self.parse_to_numeric(self.price_to_precision(market['symbol'], newPrice))
        if stopLoss is not None:
            stopLossPrice = self.safe_number_2(stopLoss, 'triggerPrice', 'price')
            request['sl'] = self.parse_to_numeric(self.price_to_precision(market['symbol'], stopLossPrice))
        if takeProfit is not None:
            takeProfitPrice = self.safe_number_2(takeProfit, 'triggerPrice', 'price')
            request['tp'] = self.parse_to_numeric(self.price_to_precision(market['symbol'], takeProfitPrice))
        response = await self.privatePatchV1AccountsIdOrdersTicket(self.extend(request, query))
        # the answer is the record of the change, the order itself is still pending
        order = self.parse_order(self.extend({
            'order': id,
        }, response), market)
        order['status'] = 'open'
        return order

    async def cancel_order(self, id: str, symbol: Str = None, params: dict = {}) -> Order:
        """
        cancels a pending order

        https://zetaapi.cloud/docs/api#trading

        :param str id: order id
        :param str [symbol]: unified symbol of the market the order was made in
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns dict: An `order structure <https://docs.ccxt.com/#/?id=order-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        market = None
        if symbol is not None:
            market = self.market(symbol)
        accountId = await self.get_account_id(params)
        request = {
            'id': accountId,
            'ticket': id,
        }
        response = await self.privateDeleteV1AccountsIdOrdersTicket(self.extend(request, self.omit(params, 'accountId')))
        #
        #     {
        #         "id": "5f0c6f2a-7a43-4a55-9b53-0a8f1c1d2e3f",
        #         "action": "cancel",
        #         "status": "done",
        #         "symbol": "BTCUSD",
        #         "order": 706620208,
        #         "retcode": 10009,
        #         "error": null
        #     }
        #
        order = self.parse_order(self.extend({
            'order': id,
        }, response), market)
        order['status'] = 'canceled'
        return order

    async def cancel_all_orders(self, symbol: Str = None, params: dict = {}) -> list[Order]:
        """
        cancel all pending orders

        https://zetaapi.cloud/docs/api#trading

        :param str [symbol]: unified market symbol, only orders in the market of this symbol are cancelled when symbol is not None
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns dict[]: a list of `order structures <https://docs.ccxt.com/#/?id=order-structure>`
        """
        orders = await self.fetch_open_orders(symbol, None, None, params)
        result = []
        for i in range(0, len(orders)):
            order = orders[i]
            cancelled = await self.cancel_order(self.safe_string(order, 'id'), self.safe_string(order, 'symbol'), params)
            result.append(cancelled)
        return result

    async def fetch_open_orders(self, symbol: Str = None, since: Int = None, limit: Int = None, params: dict = {}) -> list[Order]:
        """
        fetch all pending orders

        https://zetaapi.cloud/docs/api#account-data

        :param str [symbol]: unified market symbol
        :param int [since]: the earliest time in ms to fetch open orders for
        :param int [limit]: the maximum number of open order structures to retrieve
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns Order[]: a list of `order structures <https://docs.ccxt.com/#/?id=order-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        market = None
        if symbol is not None:
            market = self.market(symbol)
        accountId = await self.get_account_id(params)
        request = {
            'id': accountId,
        }
        response = await self.privateGetV1AccountsIdOrders(self.extend(request, self.omit(params, 'accountId')))
        #
        #     {
        #         "asOf": "2026-12-27T00:14:15.856Z",
        #         "stale": false,
        #         "data": [
        #             {
        #                 "ticket": 706620208,
        #                 "symbol": "BTCUSD",
        #                 "brokerSymbol": "BTCUSDm",
        #                 "type": "buy_limit",
        #                 "volume": 0.01,
        #                 "price": 39512.62,
        #                 "sl": 34573.54,
        #                 "tp": null,
        #                 "createdAt": "2026-12-27T00:36:11.000Z",
        #                 "expiration": null,
        #                 "comment": "",
        #                 "magic": "5611857469292781570"
        #             }
        #         ]
        #     }
        #
        data = self.safe_list(response, 'data', [])
        return self.parse_orders(data, market, since, limit)

    async def fetch_order(self, id: str, symbol: Str = None, params: dict = {}) -> Order:
        """
        fetches information on an order by the id createOrder returned, or by the id of Zeta's own record (order['info']['id'])

        https://zetaapi.cloud/docs/api#trading

        :param str id: the order id
        :param str [symbol]: unified symbol of the market the order was made in
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param int [params.since]: how far back to look for a filled order, 89 days by default
        :param str [params.accountId]: the Zeta account id
        :returns dict: An `order structure <https://docs.ccxt.com/#/?id=order-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        market = None
        if symbol is not None:
            market = self.market(symbol)
        if id.find('-') >= 0:
            # Zeta's record of a trading action
            accountId = await self.get_account_id(params)
            request = {
                'id': accountId,
                'orderId': id,
            }
            response = await self.privateGetV1AccountsIdOrdersOrderId(self.extend(request, self.omit(params, 'accountId')))
            return self.parse_order(response, market)
        openOrders = await self.fetch_open_orders(symbol, None, None, params)
        for i in range(0, len(openOrders)):
            openOrder = openOrders[i]
            if self.safe_string(openOrder, 'id') == id:
                return openOrder
        # the deals of the last 90 days, the longest range of one request
        since = self.safe_integer(params, 'since')
        if since is None:
            since = self.milliseconds() - 7689600000  # 89 days
        trades = await self.fetch_my_trades(symbol, since, None, self.omit(params, 'since'))
        hasEntry = False
        for i in range(0, len(trades)):
            trade = trades[i]
            info = self.safe_dict(trade, 'info', {})
            if (self.safe_string(trade, 'order') == id) and (self.safe_string(info, 'entry') == 'in'):
                hasEntry = True
        # on MetaTrader 4 the opening and the closing row of a trade carry the same ticket,
        # the order is the opening one
        orderTrades = []
        deals = []
        for i in range(0, len(trades)):
            trade = trades[i]
            info = self.safe_dict(trade, 'info', {})
            isEntry = (self.safe_string(info, 'entry') == 'in')
            if (self.safe_string(trade, 'order') == id) and (not hasEntry or isEntry):
                orderTrades.append(trade)
                deals.append(info)
        orderTradesLength = len(orderTrades)
        if orderTradesLength == 0:
            raise OrderNotFound(self.id + ' fetchOrder() found no order ' + id)
        first = orderTrades[0]
        firstSymbol = self.safe_string(first, 'symbol')
        return self.safe_order({
            'info': deals,
            'id': id,
            'symbol': firstSymbol,
            'side': self.safe_string(first, 'side'),
            'status': 'closed',
            'timestamp': self.safe_integer(first, 'timestamp'),
            'datetime': self.safe_string(first, 'datetime'),
            'trades': orderTrades,
        }, self.market(firstSymbol))

    def parse_order_status(self, status: Str, action: Str = None) -> Str:
        if (status == 'done') and (action is not None):
            # 'done' is the outcome of a change or of a cancel, not of a fill
            if action.find('cancel') >= 0:
                return 'canceled'
            if action.find('modify') >= 0:
                return 'open'
        # 'pending', 'sent' and 'unknown' mean the broker has not answered yet: the order may exist,
        # fetchOrder with the same id finds out. A partial fill of a market order leaves no resting rest.
        statuses = {
            'filled': 'closed',
            'partially_filled': 'closed',
            'placed': 'open',
            'pending': 'open',
            'sent': 'open',
            'unknown': 'open',
            'done': 'closed',
            'rejected': 'rejected',
            'cancelled': 'canceled',
            'canceled': 'canceled',
        }
        return self.safe_string(statuses, status)

    def parse_order(self, order: dict, market: Market = None) -> Order:
        #
        # a trading action (createOrder, editOrder, cancelOrder, closePosition, fetchOrder)
        #
        #     {
        #         "id": "0b6f5f0e-6d0f-4d0c-a4c5-3f3a5f0f7a11",
        #         "action": "place",
        #         "status": "filled",
        #         "symbol": "EURUSD",
        #         "side": "buy",
        #         "type": "market",
        #         "volume": 0.01,
        #         "position": 123456789,
        #         "order": 123456789,
        #         "fillPrice": 1.10566,
        #         "filledVolume": 0.01,
        #         "sl": 1.095,
        #         "tp": 1.115,
        #         "clientRef": "my-signal-42",
        #         "createdAt": "2026-12-27T00:32:20.120Z",
        #         "updatedAt": "2026-12-27T00:32:20.611Z"
        #     }
        #
        # a pending order (fetchOpenOrders)
        #
        #     {
        #         "ticket": 706620208,
        #         "symbol": "BTCUSD",
        #         "type": "buy_limit",
        #         "volume": 0.01,
        #         "price": 39512.62,
        #         "sl": 34573.54,
        #         "tp": null,
        #         "createdAt": "2026-12-27T00:36:11.000Z",
        #         "expiration": null
        #     }
        #
        marketId = self.safe_string(order, 'symbol')
        marketResolved = self.safe_market(marketId, market)
        ticket = self.safe_string(order, 'ticket')
        rawType = self.safe_string(order, 'type', '')
        side = self.safe_string(order, 'side')
        type = rawType
        price = self.safe_string(order, 'price')
        triggerPrice = None
        status = None
        id = None
        filled = None
        timeInForce = None
        if ticket is not None:
            # buy_limit, sell_limit, buy_stop, sell_stop, buy_stop_limit, sell_stop_limit
            parts = rawType.split('_')
            side = self.safe_string(parts, 0)
            last = self.safe_string(parts, len(parts) - 1)
            type = 'limit' if (last == 'limit') else 'market'
            if rawType.find('stop') >= 0:
                triggerPrice = price
                if type == 'market':
                    price = None
            status = 'open'
            id = ticket
            filled = '0'
            timeInForce = 'GTC'
            if self.safe_string(order, 'expiration') is not None:
                timeInForce = 'GTD'
        else:
            if rawType == 'stop':
                type = 'market'
                triggerPrice = price
                price = None
            status = self.parse_order_status(self.safe_string(order, 'status'), self.safe_string(order, 'action'))
            # the MetaTrader ticket when there is one, the number open orders and trades carry
            id = self.safe_string_n(order, ['order', 'position', 'id'])
            filled = self.safe_string(order, 'filledVolume')
        if type == '':
            type = None
        timestamp = self.parse8601(self.safe_string(order, 'createdAt'))
        return self.safe_order({
            'info': order,
            'id': id,
            'clientOrderId': self.safe_string(order, 'clientRef'),
            'timestamp': timestamp,
            'datetime': self.iso8601(timestamp),
            'lastTradeTimestamp': None,
            'lastUpdateTimestamp': self.parse8601(self.safe_string(order, 'updatedAt')),
            'symbol': marketResolved['symbol'],
            'type': type,
            'timeInForce': timeInForce,
            'postOnly': None,
            'reduceOnly': None,
            'side': side,
            'price': price,
            'triggerPrice': triggerPrice,
            'stopLossPrice': self.safe_string(order, 'sl'),
            'takeProfitPrice': self.safe_string(order, 'tp'),
            'amount': self.safe_string(order, 'volume'),
            'filled': filled,
            'remaining': None,
            'average': self.safe_string(order, 'fillPrice'),
            'cost': None,
            'status': status,
            'fee': None,
            'trades': None,
        }, marketResolved)

    async def fetch_my_trades(self, symbol: Str = None, since: Int = None, limit: Int = None, params: dict = {}) -> list[Trade]:
        """
        fetch all executed deals of the account, deposits and other balance rows are left out

        https://zetaapi.cloud/docs/api#account-data

        :param str [symbol]: unified market symbol
        :param int [since]: the earliest time in ms to fetch trades for, the last 7 days without it; 90 days from since at most
        :param int [limit]: the maximum number of trade structures to retrieve, 1000 at most
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param int [params.until]: the latest time in ms to fetch trades for
        :param str [params.accountId]: the Zeta account id
        :returns Trade[]: a list of `trade structures <https://docs.ccxt.com/#/?id=trade-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        market = None
        if symbol is not None:
            market = self.market(symbol)
        accountId = await self.get_account_id(params)
        until = self.safe_integer(params, 'until')
        query = self.omit(params, ['accountId', 'until'])
        # the API cuts a range to its newest rows before any filter, so the most rows are asked for
        # and symbol, since and limit are applied here
        request = {
            'id': accountId,
            'limit': 1000,
        }
        rangeEnd = until
        if since is not None:
            request['from'] = self.iso8601(since)
            # one request covers 90 days at most
            longestEnd = ((since + 7776000000)) - 60000
            if (rangeEnd is None) and (longestEnd < self.milliseconds()):
                rangeEnd = longestEnd
        if rangeEnd is not None:
            request['to'] = self.iso8601(rangeEnd)
        response = await self.privateGetV1AccountsIdHistoryDeals(self.extend(request, query))
        #
        #     {
        #         "data": [
        #             {
        #                 "ticket": 632120431,
        #                 "order": 706584431,
        #                 "positionId": 706582636,
        #                 "symbol": "BTCUSD",
        #                 "brokerSymbol": "BTCUSDm",
        #                 "type": "sell",
        #                 "entry": "out",
        #                 "volume": 0.01,
        #                 "price": 49285,
        #                 "profit": 0.08,
        #                 "commission": 0,
        #                 "swap": 0,
        #                 "fee": 0,
        #                 "sl": null,
        #                 "tp": null,
        #                 "reason": "expert",
        #                 "time": "2026-12-26T23:03:38.417Z",
        #                 "comment": "z94380e74ddc7494d96a3bd48",
        #                 "magic": "5279204919140448589"
        #             }
        #         ],
        #         "truncated": false
        #     }
        #
        data = self.safe_list(response, 'data', [])
        # a range with more rows answers its newest ones: page back to since
        truncated = self.safe_bool(response, 'truncated', False)
        pages = 0
        while truncated and (since is not None) and (pages < 20):
            pages = pages + 1
            earliest = self.parse8601(self.safe_string(self.safe_dict(data, 0, {}), 'time'))
            if earliest is None:
                break
            request['to'] = self.iso8601(((earliest + (-1))))
            older = await self.privateGetV1AccountsIdHistoryDeals(self.extend(request, query))
            olderData = self.safe_list(older, 'data', [])
            data = (olderData + data)
            truncated = self.safe_bool(older, 'truncated', False)
        deals = []
        for i in range(0, len(data)):
            dealType = self.safe_string(data[i], 'type')
            if (dealType == 'buy') or (dealType == 'sell'):
                deals.append(data[i])
        return self.parse_trades(deals, market, since, limit)

    def parse_trade(self, trade: dict, market: Market = None) -> Trade:
        marketId = self.safe_string(trade, 'symbol')
        marketResolved = self.safe_market(marketId, market)
        timestamp = self.parse8601(self.safe_string(trade, 'time'))
        # the commission and the fee of a deal are in the account currency
        # MetaTrader books a charge as a negative number, a fee cost is positive and a rebate negative
        commission = self.safe_number(trade, 'commission', 0)
        fee = self.safe_number(trade, 'fee', 0)
        charged = ((commission if isinstance(commission, (int, float)) else 0) + (fee if isinstance(fee, (int, float)) else 0))
        feeCost = 0
        if charged != 0:
            feeCost = 0 - charged
        # on MetaTrader 4 the closing row of a trade carries the ticket of the opening one
        id = self.safe_string(trade, 'ticket')
        if (id is not None) and (self.safe_string(trade, 'entry') == 'out') and (id == self.safe_string(trade, 'positionId')):
            id = id + '-out'
        return self.safe_trade({
            'info': trade,
            'id': id,
            'order': self.safe_string(trade, 'order'),
            'timestamp': timestamp,
            'datetime': self.iso8601(timestamp),
            'symbol': marketResolved['symbol'],
            'type': None,
            'side': self.safe_string(trade, 'type'),
            'takerOrMaker': None,
            'price': self.safe_string(trade, 'price'),
            'amount': self.safe_string(trade, 'volume'),
            'cost': None,
            'fee': {
                'cost': feeCost,
                'currency': None,
            },
        }, marketResolved)

    async def fetch_positions(self, symbols: Strings = None, params: dict = {}) -> list[Position]:
        """
        fetch all open positions

        https://zetaapi.cloud/docs/api#account-data

        :param str[] [symbols]: list of unified market symbols
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.accountId]: the Zeta account id
        :returns dict[]: a list of `position structure <https://docs.ccxt.com/#/?id=position-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        symbolsNormalized = self.market_symbols(symbols)
        accountId = await self.get_account_id(params)
        request = {
            'id': accountId,
        }
        response = await self.privateGetV1AccountsIdPositions(self.extend(request, self.omit(params, 'accountId')))
        #
        #     {
        #         "asOf": "2026-12-27T00:32:22.766Z",
        #         "stale": false,
        #         "data": [
        #             {
        #                 "ticket": 706619107,
        #                 "symbol": "BTCUSD",
        #                 "brokerSymbol": "BTCUSDm",
        #                 "side": "buy",
        #                 "volume": 0.01,
        #                 "openPrice": 49396.96,
        #                 "currentPrice": 49389.92,
        #                 "sl": null,
        #                 "tp": null,
        #                 "profit": -0.07,
        #                 "swap": 0,
        #                 "openTime": "2026-12-27T00:32:20.000Z",
        #                 "comment": "",
        #                 "magic": "5611857469292781570"
        #             }
        #         ]
        #     }
        #
        data = self.safe_list(response, 'data', [])
        result = []
        for i in range(0, len(data)):
            result.append(self.parse_position(data[i]))
        return self.filter_by_array_positions(result, 'symbol', symbolsNormalized)

    async def fetch_positions_for_symbol(self, symbol: str, params: dict = {}) -> list[Position]:
        """
        fetch the open positions of a market, a hedging account can hold several on one symbol

        https://zetaapi.cloud/docs/api#account-data

        :param str symbol: unified market symbol
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :returns dict[]: a list of `position structure <https://docs.ccxt.com/#/?id=position-structure>`
        """
        return await self.fetch_positions([symbol], params)

    async def fetch_position(self, symbol: str, params: dict = {}) -> Position:
        """
        fetch the position of a market

        https://zetaapi.cloud/docs/api#account-data

        :param str symbol: unified market symbol of the market the position is held in
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.ticket]: the position to pick when a hedging account holds several on the symbol
        :param str [params.accountId]: the Zeta account id
        :returns dict: a `position structure <https://docs.ccxt.com/#/?id=position-structure>`
        """
        ticket = self.safe_string(params, 'ticket')
        positions = await self.fetch_positions([symbol], self.omit(params, 'ticket'))
        found = []
        for i in range(0, len(positions)):
            position = positions[i]
            if (ticket is None) or (self.safe_string(position, 'id') == ticket):
                found.append(position)
        foundLength = len(found)
        if foundLength > 1:
            raise ArgumentsRequired(self.id + ' fetchPosition() found ' + str(foundLength) + ' positions on ' + symbol + ', set params["ticket"] or use fetchPositions()')
        if foundLength == 1:
            onlyPosition = self.safe_dict(found, 0)
            return onlyPosition
        market = self.market(symbol)
        return self.safe_position({
            'info': {},
            'symbol': market['symbol'],
            'contracts': 0,
        })

    def parse_position(self, position: dict, market: Market = None) -> Position:
        marketId = self.safe_string(position, 'symbol')
        marketResolved = self.safe_market(marketId, market)
        timestamp = self.parse8601(self.safe_string(position, 'openTime'))
        rawSide = self.safe_string(position, 'side')
        side = 'long' if (rawSide == 'buy') else 'short'
        return self.safe_position({
            'info': position,
            'id': self.safe_string(position, 'ticket'),
            'symbol': marketResolved['symbol'],
            'timestamp': timestamp,
            'datetime': self.iso8601(timestamp),
            'lastUpdateTimestamp': None,
            'hedged': None,
            'side': side,
            'contracts': self.safe_number(position, 'volume'),
            'contractSize': self.safe_number(marketResolved, 'contractSize'),
            'entryPrice': self.safe_number(position, 'openPrice'),
            'markPrice': self.safe_number(position, 'currentPrice'),
            'notional': None,
            'leverage': None,
            'collateral': None,
            'initialMargin': None,
            'maintenanceMargin': None,
            'initialMarginPercentage': None,
            'maintenanceMarginPercentage': None,
            'unrealizedPnl': self.safe_number(position, 'profit'),
            'liquidationPrice': None,
            'marginMode': 'cross',
            'marginRatio': None,
            'percentage': None,
            'stopLossPrice': self.safe_number(position, 'sl'),
            'takeProfitPrice': self.safe_number(position, 'tp'),
        })

    async def close_position(self, symbol: str, side: Str = None, params: dict = {}) -> Order:
        """
        closes an open position, or a part of it

        https://zetaapi.cloud/docs/api#trading

        :param str symbol: unified CCXT market symbol
        :param str [side]: 'long' or 'short' ('buy' or 'sell' mean the same), to pick the position of that side
        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.ticket]: the position to close when a hedging account holds several on the symbol
        :param float [params.amount]: how many lots to close, the whole position by default
        :param str [params.idempotencyKey]: send an interrupted close again with the same key and it never trades twice
        :param str [params.accountId]: the Zeta account id
        :returns dict: an `order structure <https://docs.ccxt.com/#/?id=order-structure>`
        """
        if self.markets is None:
            await self.load_markets()
        market = self.market(symbol)
        accountId = await self.get_account_id(params)
        ticket = self.safe_string(params, 'ticket')
        amount = self.safe_number(params, 'amount')
        idempotencyKey = self.safe_string(params, 'idempotencyKey', self.uuid())
        query = self.omit(params, ['accountId', 'ticket', 'amount', 'idempotencyKey'])
        positionSide = side
        if side == 'buy':
            positionSide = 'long'
        elif side == 'sell':
            positionSide = 'short'
        wantedSide = positionSide
        if ticket is None:
            positions = await self.fetch_positions([market['symbol']], {
                'accountId': accountId,
            })
            found = []
            for i in range(0, len(positions)):
                position = positions[i]
                if (wantedSide is None) or (self.safe_string(position, 'side') == wantedSide):
                    found.append(position)
            foundLength = len(found)
            if foundLength == 0:
                raise OrderNotFound(self.id + ' closePosition() found no open position on ' + symbol)
            if foundLength > 1:
                raise ArgumentsRequired(self.id + ' closePosition() found ' + str(foundLength) + ' positions on ' + symbol + ', set params["ticket"] or use closeAllPositions()')
            ticket = self.safe_string(found[0], 'id')
            positionSide = self.safe_string(found[0], 'side')
        elif positionSide is None:
            # the side of the position tells the side of the closing order
            held = await self.fetch_positions([market['symbol']], {
                'accountId': accountId,
            })
            for i in range(0, len(held)):
                if self.safe_string(held[i], 'id') == ticket:
                    positionSide = self.safe_string(held[i], 'side')
        request = {
            'id': accountId,
            'ticket': ticket,
            'idempotencyKey': idempotencyKey,
        }
        if amount is not None:
            request['volume'] = self.parse_to_numeric(self.amount_to_precision(market['symbol'], amount))
        response = await self.privatePostV1AccountsIdPositionsTicketClose(self.extend(request, query))
        #
        #     {
        #         "id": "8d1b0f6e-2f2b-4c0e-9d0e-6c5e3b2a1f00",
        #         "action": "close",
        #         "status": "filled",
        #         "symbol": "BTCUSD",
        #         "volume": 0.01,
        #         "position": 706620108,
        #         "order": 706620154,
        #         "fillPrice": 49389.9,
        #         "filledVolume": 0.01,
        #         "retcode": 10009,
        #         "error": null
        #     }
        #
        order = self.parse_order(response, market)
        if (order['side'] is None) and (positionSide is not None):
            # closing a long position sells
            order['side'] = 'sell' if (positionSide == 'long') else 'buy'
        return order

    async def close_all_positions(self, params: dict = {}) -> list[Order]:
        """
        closes all open positions

        https://zetaapi.cloud/docs/api#trading

        :param dict [params]: extra parameters specific to the exchange API endpoint
        :param str [params.symbol]: close the positions of this unified market symbol only
        :param str [params.accountId]: the Zeta account id
        :returns dict[]: a list of `order structures <https://docs.ccxt.com/#/?id=order-structure>`
        """
        symbol = self.safe_string(params, 'symbol')
        # every close is its own order: one idempotency key or one amount cannot serve them all
        query = self.omit(params, ['symbol', 'idempotencyKey', 'amount'])
        symbols = None
        if symbol is not None:
            symbols = [symbol]
        positions = await self.fetch_positions(symbols, query)
        result = []
        for i in range(0, len(positions)):
            position = positions[i]
            request = {
                'ticket': self.safe_string(position, 'id'),
            }
            order = await self.close_position(self.safe_string(position, 'symbol'), self.safe_string(position, 'side'), self.extend(request, query))
            result.append(order)
        return result

    def sign(self, path: str, api: list[str] = ['public'], method: str = 'GET', params: dict = {}) -> dict:
        access = api[0]
        baseUrl = self.urls['api'][access]
        url = baseUrl + '/' + self.implode_params(path, params)
        idempotencyKey = self.safe_string(params, 'idempotencyKey')
        query = self.omit(params, (self.extract_params(path) + ['idempotencyKey']))
        headersValue = {}
        if access == 'private':
            self.check_required_credentials()
            headersValue['Authorization'] = 'Bearer ' + self.apiKey
        if idempotencyKey is not None:
            headersValue['Idempotency-Key'] = idempotencyKey
        bodyJson = None
        if (method == 'GET') or (method == 'DELETE'):
            if len(query) > 0:
                url += '?' + self.urlencode(query)
        else:
            # an empty object, not an empty list (php encodes an empty array as [])
            bodyJson = '{}'
            if len(query) > 0:
                bodyJson = self.json(query)
            headersValue['Content-Type'] = 'application/json'
        return {
            'url': url,
            'method': method,
            'body': bodyJson,
            'headers': headersValue,
        }

    def handle_errors(self, code: int, reason: str, url: str, method: str, headers: dict, body: str, response: dict | list | None, requestHeaders: dict, requestBody: Str) -> Bool:
        if response is None:
            return None  # default error handler
        #
        #     { "error": { "code": "symbol_not_found", "message": "Unknown symbol: NOPE123", "requestId": "451e6410-4f47-4814-accd-605278a19f4a" } }
        #
        error = self.safe_dict(response, 'error')
        if error is None:
            return None
        errorCode = self.safe_string(error, 'code')
        feedback = self.id + ' ' + body
        if errorCode is not None:
            self.throw_exactly_matched_exception(self.exceptions['exact'], errorCode, feedback)
        if code == 422:
            raise InvalidOrder(feedback)  # the broker refused the trade
        if code >= 500:
            raise ExchangeNotAvailable(feedback)
        raise ExchangeError(feedback)
