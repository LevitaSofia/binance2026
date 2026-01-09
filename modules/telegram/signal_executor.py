import ccxt
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional
from datetime import datetime
from enum import Enum


class ExecutionStatus(Enum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


@dataclass
class ExecutionResult:
    status: ExecutionStatus
    symbol: str
    side: str
    
    entry_order_id: Optional[str] = None
    entry_price: Optional[float] = None
    entry_amount: Optional[float] = None
    entry_cost: Optional[float] = None
    
    stop_order_id: Optional[str] = None
    target_order_ids: List[str] = None
    
    message: str = ""
    error: str = ""
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()
        if self.target_order_ids is None:
            self.target_order_ids = []
    
    def __str__(self):
        status_emoji = "✅" if self.status == ExecutionStatus.SUCCESS else "⚠️" if self.status == ExecutionStatus.PARTIAL else "❌"
        
        return f"""
{status_emoji} EXECUÇÃO: {self.status.value}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Símbolo: {self.symbol}
Lado: {self.side}
Preço Entrada: ${self.entry_price:.6f} ({self.entry_amount} unidades)
Custo Total: ${self.entry_cost:.2f}

Order IDs:
  • Entrada: {self.entry_order_id or 'N/A'}
  • Stop Loss: {self.stop_order_id or 'N/A'}
  • Targets: {len(self.target_order_ids)} ordens criadas

Mensagem: {self.message}
{f'Erro: {self.error}' if self.error else ''}
Timestamp: {self.timestamp.strftime('%Y-%m-%d %H:%M:%S')}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""


class SignalExecutor:
    
    def __init__(self, exchange: ccxt.Exchange, account_balance: float = 100.0):
        self.exchange = exchange
        self.account_balance = account_balance
        self.logger = logging.getLogger(__name__)
    
    def execute(self, signal, validation_result) -> ExecutionResult:
        self.logger.info(f"🚀 Executando trade para {signal.symbol}")
        
        try:
            if signal.signal_type.value == 'SPOT':
                return self._execute_spot(signal)
            elif signal.signal_type.value == 'FUTURES_LONG':
                return self._execute_futures_long(signal)
            elif signal.signal_type.value == 'FUTURES_SHORT':
                return self._execute_futures_short(signal)
            else:
                return ExecutionResult(
                    status=ExecutionStatus.FAILED,
                    symbol=signal.symbol,
                    side='UNKNOWN',
                    error=f"Tipo de sinal desconhecido: {signal.signal_type.value}"
                )
        
        except Exception as e:
            self.logger.error(f"Erro na execução: {e}")
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                symbol=signal.symbol,
                side='BUY',
                error=str(e)
            )
    
    def _execute_spot(self, signal) -> ExecutionResult:
        symbol = signal.symbol
        entry_price = (signal.entry_min + signal.entry_max) / 2
        
        position_size_usd = (self.account_balance * signal.allocation_percent) / 100
        amount = position_size_usd / entry_price
        
        try:
            self.logger.info(f"  📊 Criando ordem SPOT BUY: {amount:.6f} {symbol} @ ${entry_price:.6f}")
            
            entry_order = self.exchange.create_limit_buy_order(
                symbol=symbol,
                amount=amount,
                price=entry_price
            )
            
            entry_order_id = entry_order['id']
            actual_price = entry_order.get('price', entry_price)
            actual_amount = entry_order.get('amount', amount)
            actual_cost = entry_order.get('cost', position_size_usd)
            
            self.logger.info(f"  ✅ Ordem de entrada criada: {entry_order_id}")
            
            stop_order_id = None
            if signal.stop_type.value == 'AUTOMATIC':
                try:
                    stop_order = self.exchange.create_order(
                        symbol=symbol,
                        type='stop_loss_limit',
                        side='sell',
                        amount=actual_amount,
                        price=signal.stop_loss,
                        params={'stopPrice': signal.stop_loss}
                    )
                    stop_order_id = stop_order['id']
                    self.logger.info(f"  🛑 Stop Loss criado: {stop_order_id}")
                except Exception as e:
                    self.logger.warning(f"  ⚠️ Não foi possível criar stop automático: {e}")
            
            target_order_ids = []
            try:
                remaining_amount = actual_amount
                for i, target in enumerate(signal.targets):
                    target_amount = (actual_amount * target.percent) / 100
                    
                    target_order = self.exchange.create_limit_sell_order(
                        symbol=symbol,
                        amount=target_amount,
                        price=target.price
                    )
                    target_order_ids.append(target_order['id'])
                    self.logger.info(f"  🎯 Target {i+1} criado @ ${target.price:.6f}")
                    
                    remaining_amount -= target_amount
            except Exception as e:
                self.logger.warning(f"  ⚠️ Erro ao criar targets: {e}")
            
            return ExecutionResult(
                status=ExecutionStatus.SUCCESS,
                symbol=symbol,
                side='BUY',
                entry_order_id=entry_order_id,
                entry_price=actual_price,
                entry_amount=actual_amount,
                entry_cost=actual_cost,
                stop_order_id=stop_order_id,
                target_order_ids=target_order_ids,
                message=f"Ordem SPOT executada com sucesso! {len(target_order_ids)} targets criados."
            )
        
        except Exception as e:
            self.logger.error(f"  ❌ Erro na execução SPOT: {e}")
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                symbol=symbol,
                side='BUY',
                error=str(e)
            )
    
    def _execute_futures_long(self, signal) -> ExecutionResult:
        symbol = signal.symbol
        entry_price = (signal.entry_min + signal.entry_max) / 2
        leverage = signal.leverage or 2
        
        position_size_usd = (self.account_balance * signal.allocation_percent) / 100
        leveraged_size = position_size_usd * leverage
        amount = leveraged_size / entry_price
        
        try:
            self.logger.info(f"  📊 Setando alavancagem {leverage}x para {symbol}")
            try:
                self.exchange.set_leverage(leverage, symbol)
            except Exception as e:
                if 'Leverage reduction' in str(e) or '-4161' in str(e):
                    self.logger.warning(f"  ⚠️ Não foi possível alterar alavancagem (posição já existe)")
                else:
                    raise e
            
            self.logger.info(f"  📊 Criando ordem FUTURES LONG: {amount:.6f} {symbol} @ ${entry_price:.6f}")
            
            entry_order = self.exchange.create_limit_buy_order(
                symbol=symbol,
                amount=amount,
                price=entry_price
            )
            
            entry_order_id = entry_order['id']
            actual_price = entry_order.get('price', entry_price)
            actual_amount = entry_order.get('amount', amount)
            actual_cost = entry_order.get('cost', leveraged_size)
            
            self.logger.info(f"  ✅ Ordem LONG criada: {entry_order_id}")
            
            stop_order_id = None
            try:
                stop_order = self.exchange.create_order(
                    symbol=symbol,
                    type='stop_market',
                    side='sell',
                    amount=actual_amount,
                    params={'stopPrice': signal.stop_loss}
                )
                stop_order_id = stop_order['id']
                self.logger.info(f"  🛑 Stop Loss criado: {stop_order_id}")
            except Exception as e:
                self.logger.warning(f"  ⚠️ Erro ao criar stop: {e}")
            
            target_order_ids = []
            try:
                for i, target in enumerate(signal.targets):
                    target_amount = (actual_amount * target.percent) / 100
                    
                    target_order = self.exchange.create_limit_sell_order(
                        symbol=symbol,
                        amount=target_amount,
                        price=target.price
                    )
                    target_order_ids.append(target_order['id'])
                    self.logger.info(f"  🎯 Target {i+1} criado @ ${target.price:.6f}")
            except Exception as e:
                self.logger.warning(f"  ⚠️ Erro ao criar targets: {e}")
            
            return ExecutionResult(
                status=ExecutionStatus.SUCCESS,
                symbol=symbol,
                side='LONG',
                entry_order_id=entry_order_id,
                entry_price=actual_price,
                entry_amount=actual_amount,
                entry_cost=actual_cost,
                stop_order_id=stop_order_id,
                target_order_ids=target_order_ids,
                message=f"Ordem FUTURES LONG ({leverage}x) executada! {len(target_order_ids)} targets."
            )
        
        except Exception as e:
            self.logger.error(f"  ❌ Erro na execução FUTURES LONG: {e}")
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                symbol=symbol,
                side='LONG',
                error=str(e)
            )
    
    def _execute_futures_short(self, signal) -> ExecutionResult:
        symbol = signal.symbol
        entry_price = (signal.entry_min + signal.entry_max) / 2
        leverage = signal.leverage or 2
        
        position_size_usd = (self.account_balance * signal.allocation_percent) / 100
        leveraged_size = position_size_usd * leverage
        amount = leveraged_size / entry_price
        
        try:
            self.logger.info(f"  📊 Setando alavancagem {leverage}x para {symbol}")
            try:
                self.exchange.set_leverage(leverage, symbol)
            except Exception as e:
                if 'Leverage reduction' in str(e) or '-4161' in str(e):
                    self.logger.warning(f"  ⚠️ Não foi possível alterar alavancagem (posição já existe)")
                else:
                    raise e
            
            self.logger.info(f"  📊 Criando ordem FUTURES SHORT: {amount:.6f} {symbol} @ ${entry_price:.6f}")
            
            entry_order = self.exchange.create_limit_sell_order(
                symbol=symbol,
                amount=amount,
                price=entry_price
            )
            
            entry_order_id = entry_order['id']
            actual_price = entry_order.get('price', entry_price)
            actual_amount = entry_order.get('amount', amount)
            actual_cost = entry_order.get('cost', leveraged_size)
            
            self.logger.info(f"  ✅ Ordem SHORT criada: {entry_order_id}")
            
            stop_order_id = None
            try:
                stop_order = self.exchange.create_order(
                    symbol=symbol,
                    type='stop_market',
                    side='buy',
                    amount=actual_amount,
                    params={'stopPrice': signal.stop_loss}
                )
                stop_order_id = stop_order['id']
                self.logger.info(f"  🛑 Stop Loss criado: {stop_order_id}")
            except Exception as e:
                self.logger.warning(f"  ⚠️ Erro ao criar stop: {e}")
            
            target_order_ids = []
            try:
                for i, target in enumerate(signal.targets):
                    target_amount = (actual_amount * target.percent) / 100
                    
                    target_order = self.exchange.create_limit_buy_order(
                        symbol=symbol,
                        amount=target_amount,
                        price=target.price
                    )
                    target_order_ids.append(target_order['id'])
                    self.logger.info(f"  🎯 Target {i+1} criado @ ${target.price:.6f}")
            except Exception as e:
                self.logger.warning(f"  ⚠️ Erro ao criar targets: {e}")
            
            return ExecutionResult(
                status=ExecutionStatus.SUCCESS,
                symbol=symbol,
                side='SHORT',
                entry_order_id=entry_order_id,
                entry_price=actual_price,
                entry_amount=actual_amount,
                entry_cost=actual_cost,
                stop_order_id=stop_order_id,
                target_order_ids=target_order_ids,
                message=f"Ordem FUTURES SHORT ({leverage}x) executada! {len(target_order_ids)} targets."
            )
        
        except Exception as e:
            self.logger.error(f"  ❌ Erro na execução FUTURES SHORT: {e}")
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                symbol=symbol,
                side='SHORT',
                error=str(e)
            )
