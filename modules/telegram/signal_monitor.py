import ccxt
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional
from datetime import datetime
from enum import Enum
import time


class PositionStatus(Enum):
    OPEN = "OPEN"
    PARTIAL = "PARTIAL"
    CLOSED = "CLOSED"
    STOPPED = "STOPPED"


@dataclass
class Position:
    symbol: str
    side: str
    entry_price: float
    amount: float
    entry_cost: float
    
    entry_order_id: str
    stop_order_id: Optional[str]
    target_order_ids: List[str]
    
    signal_data: Dict
    
    status: PositionStatus = PositionStatus.OPEN
    targets_hit: int = 0
    current_profit_usd: float = 0.0
    current_profit_pct: float = 0.0
    
    opened_at: datetime = None
    closed_at: Optional[datetime] = None
    
    def __post_init__(self):
        if self.opened_at is None:
            self.opened_at = datetime.now()
    
    def update_pnl(self, current_price: float):
        if self.side in ['BUY', 'LONG']:
            self.current_profit_usd = (current_price - self.entry_price) * self.amount
            self.current_profit_pct = ((current_price - self.entry_price) / self.entry_price) * 100
        else:
            self.current_profit_usd = (self.entry_price - current_price) * self.amount
            self.current_profit_pct = ((self.entry_price - current_price) / self.entry_price) * 100
    
    def __str__(self):
        profit_emoji = "🟢" if self.current_profit_usd > 0 else "🔴" if self.current_profit_usd < 0 else "⚪"
        
        return f"""
{profit_emoji} POSIÇÃO: {self.status.value}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{self.symbol} {self.side}
Entrada: ${self.entry_price:.6f} ({self.amount} unidades)
Custo: ${self.entry_cost:.2f}

P&L Atual: ${self.current_profit_usd:+.2f} ({self.current_profit_pct:+.2f}%)
Targets Atingidos: {self.targets_hit}/{len(self.target_order_ids)}

Aberta em: {self.opened_at.strftime('%Y-%m-%d %H:%M:%S')}
{f'Fechada em: {self.closed_at.strftime("%Y-%m-%d %H:%M:%S")}' if self.closed_at else ''}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""


class SignalMonitor:
    
    def __init__(self, exchange: ccxt.Exchange):
        self.exchange = exchange
        self.logger = logging.getLogger(__name__)
        self.positions: Dict[str, Position] = {}
    
    def add_position(self, execution_result, signal) -> Position:
        position = Position(
            symbol=execution_result.symbol,
            side=execution_result.side,
            entry_price=execution_result.entry_price,
            amount=execution_result.entry_amount,
            entry_cost=execution_result.entry_cost,
            entry_order_id=execution_result.entry_order_id,
            stop_order_id=execution_result.stop_order_id,
            target_order_ids=execution_result.target_order_ids,
            signal_data={
                'entry_min': signal.entry_min,
                'entry_max': signal.entry_max,
                'stop_loss': signal.stop_loss,
                'targets': [
                    {'price': t.price, 'percent': t.percent, 'profit': t.profit_percent}
                    for t in signal.targets
                ]
            }
        )
        
        self.positions[execution_result.symbol] = position
        self.logger.info(f"📊 Posição adicionada ao monitoramento: {execution_result.symbol}")
        
        return position
    
    def update_positions(self):
        for symbol, position in list(self.positions.items()):
            if position.status in [PositionStatus.CLOSED, PositionStatus.STOPPED]:
                continue
            
            try:
                ticker = self.exchange.fetch_ticker(symbol)
                current_price = ticker['last']
                
                position.update_pnl(current_price)
                
                targets_hit = 0
                for target_id in position.target_order_ids:
                    try:
                        order = self.exchange.fetch_order(target_id, symbol)
                        if order['status'] == 'closed':
                            targets_hit += 1
                    except:
                        pass
                
                position.targets_hit = targets_hit
                
                if targets_hit == len(position.target_order_ids):
                    position.status = PositionStatus.CLOSED
                    position.closed_at = datetime.now()
                    self.logger.info(f"✅ Posição {symbol} totalmente fechada (todos targets)")
                elif targets_hit > 0:
                    position.status = PositionStatus.PARTIAL
                
                if position.stop_order_id:
                    try:
                        stop_order = self.exchange.fetch_order(position.stop_order_id, symbol)
                        if stop_order['status'] == 'closed':
                            position.status = PositionStatus.STOPPED
                            position.closed_at = datetime.now()
                            self.logger.warning(f"🛑 Posição {symbol} fechada por STOP LOSS")
                    except:
                        pass
                
            except Exception as e:
                self.logger.error(f"Erro ao atualizar posição {symbol}: {e}")
    
    def get_position(self, symbol: str) -> Optional[Position]:
        return self.positions.get(symbol)
    
    def get_all_positions(self) -> List[Position]:
        return list(self.positions.values())
    
    def get_open_positions(self) -> List[Position]:
        return [p for p in self.positions.values() if p.status in [PositionStatus.OPEN, PositionStatus.PARTIAL]]
    
    def get_closed_positions(self) -> List[Position]:
        return [p for p in self.positions.values() if p.status in [PositionStatus.CLOSED, PositionStatus.STOPPED]]
    
    def get_summary(self) -> Dict:
        all_positions = self.get_all_positions()
        open_positions = self.get_open_positions()
        closed_positions = self.get_closed_positions()
        
        total_pnl = sum(p.current_profit_usd for p in all_positions)
        total_invested = sum(p.entry_cost for p in all_positions)
        
        return {
            'total_positions': len(all_positions),
            'open': len(open_positions),
            'partial': len([p for p in all_positions if p.status == PositionStatus.PARTIAL]),
            'closed': len(closed_positions),
            'stopped': len([p for p in all_positions if p.status == PositionStatus.STOPPED]),
            'total_pnl_usd': total_pnl,
            'total_invested': total_invested,
            'total_pnl_pct': (total_pnl / total_invested * 100) if total_invested > 0 else 0.0
        }
    
    def print_summary(self):
        summary = self.get_summary()
        
        print("\n" + "="*60)
        print("📊 RESUMO DE POSIÇÕES")
        print("="*60)
        print(f"Total: {summary['total_positions']}")
        print(f"  🟢 Abertas: {summary['open']}")
        print(f"  🟡 Parciais: {summary['partial']}")
        print(f"  ✅ Fechadas: {summary['closed']}")
        print(f"  🛑 Stop Loss: {summary['stopped']}")
        print(f"\nInvestido: ${summary['total_invested']:.2f}")
        print(f"P&L Total: ${summary['total_pnl_usd']:+.2f} ({summary['total_pnl_pct']:+.2f}%)")
        print("="*60 + "\n")
