import ccxt
import logging
import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class QuickTradeExecution:
    success: bool
    symbol: str
    side: str
    
    entry_price: Optional[float] = None
    amount: Optional[float] = None
    cost: Optional[float] = None
    
    order_id: Optional[str] = None
    stop_order_id: Optional[str] = None
    tp_order_id: Optional[str] = None
    
    stop_price: Optional[float] = None
    tp_price: Optional[float] = None
    
    message: str = ""
    error: str = ""


class QuickTradeExecutor:
    
    def __init__(self, exchange: ccxt.Exchange, account_balance: float = None):
        self.exchange = exchange
        self._account_balance = account_balance
        self.logger = logging.getLogger(__name__)
        
        # ✅ Ler configurações do .env
        self.default_allocation = float(os.getenv('CAPITAL_PER_TRADE_PCT', 5.0))
        self.default_leverage = int(os.getenv('FUTURES_LEVERAGE', 2))  # ✅ Ler do .env (padrão 2x)
        self.default_stop_pct = float(os.getenv('SANDRA_STOP_BASE', 2.0).replace('-', ''))
        self.default_tp_pct = float(os.getenv('SANDRA_TP_BASE', 3.0))
        
        self.logger.info(f"🔧 QuickTradeExecutor inicializado: Alavancagem={self.default_leverage}x, Alocação={self.default_allocation}%")
    
    @property
    def account_balance(self) -> float:
        """Busca saldo real da exchange (com cache de 60s)"""
        if not hasattr(self, '_balance_cache_time'):
            self._balance_cache_time = 0
        
        import time
        current_time = time.time()
        
        # Usar cache se < 60 segundos
        if current_time - self._balance_cache_time < 60 and hasattr(self, '_cached_balance'):
            return self._cached_balance
        
        try:
            balance = self.exchange.fetch_balance()
            real_balance = balance['USDT']['free']
            self._cached_balance = real_balance
            self._balance_cache_time = current_time
            self.logger.debug(f"💰 Saldo atualizado: ${real_balance:.2f}")
            return real_balance
        except Exception as e:
            self.logger.warning(f"⚠️ Erro ao buscar saldo: {e}")
            return self._account_balance or 50.0  # Fallback
    
    def cleanup_orphan_orders(self):
        """Cancela ordens órfãs (sem posição correspondente)"""
        try:
            # Buscar posições abertas
            positions = self.exchange.fetch_positions()
            symbols_with_position = set()
            
            for pos in positions:
                if float(pos.get('contracts', 0)) > 0:
                    symbols_with_position.add(pos['symbol'])
            
            # Buscar ordens abertas
            self.exchange.options['warnOnFetchOpenOrdersWithoutSymbol'] = False
            open_orders = self.exchange.fetch_open_orders()
            
            cancelled = 0
            for order in open_orders:
                symbol = order['symbol']
                if symbol not in symbols_with_position:
                    try:
                        self.exchange.cancel_order(order['id'], symbol)
                        self.logger.info(f"🗑️ Ordem órfã cancelada: {symbol} {order['type']} (ID: {order['id']})")
                        cancelled += 1
                    except Exception as e:
                        self.logger.warning(f"⚠️ Erro ao cancelar ordem {order['id']}: {e}")
            
            if cancelled > 0:
                self.logger.info(f"✅ {cancelled} ordens órfãs canceladas")
            
            return cancelled
        
        except Exception as e:
            self.logger.error(f"❌ Erro na limpeza de ordens: {e}")
            return 0
    
    def execute(self, analysis) -> QuickTradeExecution:
        if not analysis.can_execute:
            return QuickTradeExecution(
                success=False,
                symbol=analysis.symbol,
                side=analysis.direction.value,
                error="Análise não aprovada para execução"
            )
        
        try:
            symbol = analysis.symbol
            direction = analysis.direction.value
            current_price = analysis.current_price
            
            # Calcular tamanho da posição
            position_size_usd = (self.account_balance * self.default_allocation) / 100
            leveraged_size = position_size_usd * self.default_leverage
            
            # ✅ Buscar mínimo notional da Binance para cada moeda
            try:
                market = self.exchange.market(symbol)
                min_notional = float(market.get('limits', {}).get('cost', {}).get('min', 5.0))
                min_notional = max(min_notional * 1.1, 5.0)  # +10% margem, mínimo $5
            except:
                # Fallback por moeda
                if 'BTC' in symbol:
                    min_notional = 110.0
                elif 'ETH' in symbol:
                    min_notional = 25.0
                else:
                    min_notional = 6.0
            
            if leveraged_size < min_notional:
                self.logger.info(f"   ⚡ Ajustando de ${leveraged_size:.2f} para mínimo ${min_notional:.2f}")
                leveraged_size = min_notional
            
            amount = leveraged_size / current_price
            
            # ✅ Garantir quantidade mínima para Binance Futures
            try:
                market = self.exchange.market(symbol)
                min_amount = float(market.get('limits', {}).get('amount', {}).get('min', 0.01))
                
                # Calcular quantidade
                amount = leveraged_size / current_price
                
                # Se quantidade menor que mínimo, ajustar
                if amount < min_amount:
                    amount = min_amount * 1.05  # +5% margem
                    leveraged_size = amount * current_price
                    self.logger.info(f"   ⚡ Ajustando quantidade para mínimo {amount:.4f} (${leveraged_size:.2f})")
                
                # Arredondar para a precisão correta
                amount = float(self.exchange.amount_to_precision(symbol, amount))
                
            except Exception as e:
                self.logger.warning(f"⚠️ Erro ao verificar precisão: {e}")
            
            self.logger.info(f"🚀 Executando {direction} {symbol}")
            self.logger.info(f"   Preço: ${current_price:.6f}")
            self.logger.info(f"   Quantidade: {amount:.6f}")
            self.logger.info(f"   Alavancagem: {self.default_leverage}x")
            
            # Tentar definir alavancagem (ignorar erro se posição já existe)
            try:
                self.exchange.set_leverage(self.default_leverage, symbol)
                self.logger.debug(f"   ✅ Alavancagem {self.default_leverage}x definida")
            except Exception as e:
                if 'Leverage reduction' in str(e) or '-4161' in str(e):
                    self.logger.warning(f"   ⚠️ Não foi possível alterar alavancagem (posição já existe)")
                else:
                    self.logger.warning(f"   ⚠️ Erro ao definir alavancagem: {e}")
            
            if direction == 'LONG':
                order = self.exchange.create_market_buy_order(symbol, amount)
                stop_price = current_price * (1 - self.default_stop_pct / 100)
                tp_price = current_price * (1 + self.default_tp_pct / 100)
                stop_side = 'sell'
                tp_side = 'sell'
            else:
                order = self.exchange.create_market_sell_order(symbol, amount)
                stop_price = current_price * (1 + self.default_stop_pct / 100)
                tp_price = current_price * (1 - self.default_tp_pct / 100)
                stop_side = 'buy'
                tp_side = 'buy'
            
            order_id = order['id']
            actual_price = order.get('average', current_price)
            actual_amount = order.get('filled', amount)
            actual_cost = order.get('cost', leveraged_size)
            
            self.logger.info(f"   ✅ Ordem executada: {order_id}")
            
            stop_order_id = None
            try:
                stop_order = self.exchange.create_order(
                    symbol=symbol,
                    type='stop_market',
                    side=stop_side,
                    amount=actual_amount,
                    params={'stopPrice': stop_price}
                )
                stop_order_id = stop_order['id']
                self.logger.info(f"   🛑 Stop Loss: ${stop_price:.6f} (ID: {stop_order_id})")
            except Exception as e:
                self.logger.warning(f"   ⚠️ Erro ao criar stop: {e}")
            
            tp_order_id = None
            try:
                tp_order = self.exchange.create_limit_order(
                    symbol=symbol,
                    side=tp_side,
                    amount=actual_amount,
                    price=tp_price
                )
                tp_order_id = tp_order['id']
                self.logger.info(f"   🎯 Take Profit: ${tp_price:.6f} (ID: {tp_order_id})")
            except Exception as e:
                self.logger.warning(f"   ⚠️ Erro ao criar TP: {e}")
            
            return QuickTradeExecution(
                success=True,
                symbol=symbol,
                side=direction,
                entry_price=actual_price,
                amount=actual_amount,
                cost=actual_cost,
                order_id=order_id,
                stop_order_id=stop_order_id,
                tp_order_id=tp_order_id,
                stop_price=stop_price,
                tp_price=tp_price,
                message=f"{direction} executado com sucesso! Stop: ${stop_price:.6f} | TP: ${tp_price:.6f}"
            )
        
        except Exception as e:
            self.logger.error(f"❌ Erro ao executar trade: {e}")
            return QuickTradeExecution(
                success=False,
                symbol=analysis.symbol,
                side=analysis.direction.value,
                error=str(e)
            )
