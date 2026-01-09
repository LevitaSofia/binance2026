import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional
from enum import Enum


class SignalType(Enum):
    SPOT = "SPOT"
    FUTURES_LONG = "FUTURES_LONG"
    FUTURES_SHORT = "FUTURES_SHORT"


class StopType(Enum):
    MANUAL = "MANUAL"
    AUTOMATIC = "AUTOMATIC"


@dataclass
class Target:
    price: float
    percent: int
    profit_percent: float
    
    def __str__(self):
        return f"TP @ ${self.price:.4f} ({self.percent}% da posição) = +{self.profit_percent:.2f}%"


@dataclass
class SignalData:
    symbol: str
    signal_type: SignalType
    
    current_price: float
    entry_min: float
    entry_max: float
    stop_loss: float
    targets: List[Target]
    
    allocation_percent: float
    leverage: Optional[int] = None
    stop_type: StopType = StopType.MANUAL
    
    explanation: str = ""
    chart_link: str = ""
    posted_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    valid: bool = True
    error_message: str = ""
    
    risk_reward: float = 0.0
    risk_percent: float = 0.0
    total_potential_profit: float = 0.0
    
    def __str__(self):
        return f"""
╔══════════════════════════════════════════════════════════════
║ 📊 SINAL PARSEADO: {self.symbol}
╠══════════════════════════════════════════════════════════════
║ Tipo: {self.signal_type.value}
║ Preço Atual: ${self.current_price:.4f}
║ Entrada: ${self.entry_min:.4f} - ${self.entry_max:.4f}
║ Stop Loss: ${self.stop_loss:.4f} ({self.risk_percent:.2f}%)
║ 
║ Targets:
{chr(10).join([f'║   {i+1}. {t}' for i, t in enumerate(self.targets)])}
║
║ Gestão:
║   Alocação: {self.allocation_percent}%
║   Alavancagem: {self.leverage or 'N/A (SPOT)'}
║   Stop: {self.stop_type.value}
║
║ Métricas:
║   R:R: {self.risk_reward:.2f}:1
║   Lucro Potencial Total: {self.total_potential_profit:.2f}%
║
║ Status: {'✅ VÁLIDO' if self.valid else f'❌ INVÁLIDO - {self.error_message}'}
╚══════════════════════════════════════════════════════════════
"""


class TelegramSignalParser:
    
    def __init__(self):
        self.patterns = {
            'symbol': r'([A-Z]{2,10}USDT)',
            'signal_type': r'\((SPOT|LONG|SHORT|HOLDS?)\)',
            'current_price': r'[Pp]reço\s+(?:bybit|binance|atual)?:?\s*(\d+\.?\d*)',
            'posted_at': r'[Pp]ostado em:\s*(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2})',
            'updated_at': r'[Aa]tualizado em:\s*(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2})',
            'entry_range': r'[Pp]reço para compra:?\s*(\d+\.?\d*)\s*-\s*(\d+\.?\d*)',
            'buy_zone': r'(\d+)[ªº°]?\s*[Zz]ona de compra:?\s*(\d+\.?\d*)\s*-\s*(\d+\.?\d*)',
            'allocation': r'[Aa]locação.*?patrimônio:?\s*(\d+\.?\d*)\s*%',
            'leverage': r'[Aa]lavancagem:?\s*(\d+)',
            'targets': r'(\d+)[ªº°]?\s*[Zz]ona.*?venda:?\s*(\d+\.?\d*)\s*-?\s*[Vv]ender\s*(\d+)%\s*\([Ll]ucro\s*(\d+\.?\d*)%\)',
            'stop_loss': r'[Ss]toploss:?\s*(\d+\.?\d*)\s*\((-?\d+\.?\d*)%\)',
            'stop_type': r'STOP\s+(MANUAL|AUTOMÁTICO|AUTOMATICO)',
            'explanation': r'[Ee]xplicação do [Tt]rade:\s*(.+?)(?=🔗|$)',
            'chart_link': r'@?(https://[^\s]+)'
        }
    
    def parse(self, message: str) -> SignalData:
        try:
            symbol = self._extract_symbol(message)
            if not symbol:
                return self._invalid_signal("Símbolo não encontrado")
            
            signal_type = self._extract_signal_type(message)
            current_price = self._extract_float(message, 'current_price', default=0.0)
            entry_min, entry_max = self._extract_entry_range(message)
            
            if entry_min == 0 or entry_max == 0:
                return self._invalid_signal("Faixa de entrada não encontrada")
            
            stop_loss, risk_percent = self._extract_stop_loss(message)
            
            if stop_loss == 0:
                entry_avg = (entry_min + entry_max) / 2
                stop_loss = entry_avg * 0.70
                risk_percent = 30.0
            
            targets = self._extract_targets(message)
            
            if not targets:
                entry_avg = (entry_min + entry_max) / 2
                if signal_type in [SignalType.SPOT, SignalType.FUTURES_LONG]:
                    estimated_tp = entry_avg * 1.50
                else:
                    estimated_tp = entry_avg * 0.50
                
                targets = [Target(price=estimated_tp, percent=100, profit_percent=50.0)]
            
            allocation = self._extract_float(message, 'allocation', default=5.0)
            
            leverage = None
            if signal_type != SignalType.SPOT:
                leverage = self._extract_int(message, 'leverage', default=10)
            
            stop_type = self._extract_stop_type(message)
            explanation = self._extract_text(message, 'explanation')
            chart_link = self._extract_text(message, 'chart_link')
            posted_at = self._extract_datetime(message, 'posted_at')
            updated_at = self._extract_datetime(message, 'updated_at')
            
            entry_avg = (entry_min + entry_max) / 2
            risk_reward = self._calculate_risk_reward(entry_avg, stop_loss, targets)
            total_profit = self._calculate_total_profit(entry_avg, targets)
            
            signal = SignalData(
                symbol=symbol,
                signal_type=signal_type,
                current_price=current_price,
                entry_min=entry_min,
                entry_max=entry_max,
                stop_loss=stop_loss,
                targets=targets,
                allocation_percent=allocation,
                leverage=leverage,
                stop_type=stop_type,
                explanation=explanation,
                chart_link=chart_link,
                posted_at=posted_at,
                updated_at=updated_at,
                risk_reward=risk_reward,
                risk_percent=abs(risk_percent),
                total_potential_profit=total_profit,
                valid=True
            )
            
            if not self._basic_validation(signal):
                signal.valid = False
                signal.error_message = "Dados incompletos ou inválidos"
            
            return signal
        
        except Exception as e:
            return self._invalid_signal(f"Erro no parsing: {str(e)}")
    
    def _extract_symbol(self, message: str) -> str:
        match = re.search(self.patterns['symbol'], message, re.IGNORECASE)
        if match:
            symbol = match.group(1).upper()
            if not symbol.endswith('USDT'):
                symbol += 'USDT'
            return symbol.replace('USDT', '/USDT')
        return ""
    
    def _extract_signal_type(self, message: str) -> SignalType:
        match = re.search(self.patterns['signal_type'], message, re.IGNORECASE)
        if match:
            signal_type = match.group(1).upper()
            if signal_type in ['SPOT', 'HOLD', 'HOLDS']:
                return SignalType.SPOT
            elif signal_type == 'LONG':
                return SignalType.FUTURES_LONG
            elif signal_type == 'SHORT':
                return SignalType.FUTURES_SHORT
        return SignalType.SPOT
    
    def _extract_entry_range(self, message: str) -> tuple:
        match = re.search(self.patterns['entry_range'], message, re.IGNORECASE)
        if match:
            entry_min = float(match.group(1))
            entry_max = float(match.group(2))
            return entry_min, entry_max
        
        matches = re.finditer(self.patterns['buy_zone'], message, re.IGNORECASE)
        buy_zones = []
        for match in matches:
            zone_min = float(match.group(2))
            zone_max = float(match.group(3))
            buy_zones.append((zone_min, zone_max))
        
        if buy_zones:
            all_mins = [z[0] for z in buy_zones]
            all_maxs = [z[1] for z in buy_zones]
            return min(all_mins), max(all_maxs)
        
        return 0.0, 0.0
    
    def _extract_targets(self, message: str) -> List[Target]:
        targets = []
        matches = re.finditer(self.patterns['targets'], message, re.IGNORECASE | re.DOTALL)
        for match in matches:
            target = Target(
                price=float(match.group(2)),
                percent=int(match.group(3)),
                profit_percent=float(match.group(4))
            )
            targets.append(target)
        return sorted(targets, key=lambda t: t.price)
    
    def _extract_stop_loss(self, message: str) -> tuple:
        match = re.search(self.patterns['stop_loss'], message, re.IGNORECASE)
        if match:
            stop_price = float(match.group(1))
            stop_percent = float(match.group(2))
            return stop_price, stop_percent
        return 0.0, 0.0
    
    def _extract_stop_type(self, message: str) -> StopType:
        match = re.search(self.patterns['stop_type'], message, re.IGNORECASE)
        if match and 'MANUAL' in match.group(1).upper():
            return StopType.MANUAL
        return StopType.AUTOMATIC
    
    def _extract_float(self, message: str, pattern_key: str, default: float = 0.0) -> float:
        if pattern_key not in self.patterns:
            return default
        match = re.search(self.patterns[pattern_key], message, re.IGNORECASE)
        return float(match.group(1)) if match else default
    
    def _extract_int(self, message: str, pattern_key: str, default: int = 0) -> int:
        if pattern_key not in self.patterns:
            return default
        match = re.search(self.patterns[pattern_key], message, re.IGNORECASE)
        return int(match.group(1)) if match else default
    
    def _extract_text(self, message: str, pattern_key: str) -> str:
        if pattern_key not in self.patterns:
            return ""
        match = re.search(self.patterns[pattern_key], message, re.IGNORECASE | re.DOTALL)
        return match.group(1).strip() if match else ""
    
    def _extract_datetime(self, message: str, pattern_key: str) -> Optional[datetime]:
        if pattern_key not in self.patterns:
            return None
        match = re.search(self.patterns[pattern_key], message, re.IGNORECASE)
        if match:
            try:
                date_str = match.group(1)
                return datetime.strptime(date_str, '%d/%m/%Y %H:%M:%S')
            except:
                return None
        return None
    
    def _calculate_risk_reward(self, entry: float, stop: float, targets: List[Target]) -> float:
        if not targets:
            return 0.0
        
        risk = abs(entry - stop)
        if risk == 0:
            return 0.0
        
        weighted_reward = 0.0
        for target in targets:
            reward = abs(target.price - entry)
            weight = target.percent / 100
            weighted_reward += reward * weight
        
        return weighted_reward / risk if risk > 0 else 0.0
    
    def _calculate_total_profit(self, entry: float, targets: List[Target]) -> float:
        total = 0.0
        for target in targets:
            weight = target.percent / 100
            total += target.profit_percent * weight
        return total
    
    def _basic_validation(self, signal: SignalData) -> bool:
        if signal.entry_min <= 0 or signal.entry_max <= 0:
            return False
        if signal.stop_loss <= 0:
            return False
        if not signal.targets:
            return False
        if signal.allocation_percent <= 0 or signal.allocation_percent > 100:
            return False
        if signal.entry_min > signal.entry_max:
            return False
        
        if signal.signal_type in [SignalType.SPOT, SignalType.FUTURES_LONG]:
            if signal.entry_max > 0 and signal.stop_loss > signal.entry_max:
                return False
            for target in signal.targets:
                if target.price <= signal.entry_min:
                    return False
        
        return True
    
    def _invalid_signal(self, error: str) -> SignalData:
        return SignalData(
            symbol="",
            signal_type=SignalType.SPOT,
            current_price=0.0,
            entry_min=0.0,
            entry_max=0.0,
            stop_loss=0.0,
            targets=[],
            allocation_percent=0.0,
            valid=False,
            error_message=error
        )
