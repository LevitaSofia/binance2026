import ccxt
import numpy as np
from typing import Dict, List
import logging


class TechnicalValidator:
    
    def __init__(self, exchange: ccxt.Exchange):
        self.exchange = exchange
        self.logger = logging.getLogger(__name__)
    
    def validate(self, signal) -> Dict:
        try:
            symbol = signal.symbol
            
            candles = self.exchange.fetch_ohlcv(symbol, '1h', limit=200)
            if not candles or len(candles) < 50:
                return self._error_result("Dados insuficientes")
            
            close = np.array([c[4] for c in candles])
            high = np.array([c[2] for c in candles])
            low = np.array([c[3] for c in candles])
            volume = np.array([c[5] for c in candles])
            
            rsi = self._calculate_rsi(close, period=14)
            ema20 = self._calculate_ema(close, period=20)
            ema50 = self._calculate_ema(close, period=50)
            ema200 = self._calculate_ema(close, period=200)
            macd_hist = self._calculate_macd(close)
            
            current_price = close[-1]
            
            score = 0
            checks = []
            risks = []
            opportunities = []
            
            if 40 <= rsi <= 60:
                score += 30
                checks.append(f"✅ RSI neutro ({rsi:.1f})")
            elif 30 <= rsi <= 70:
                score += 20
                checks.append(f"✅ RSI aceitável ({rsi:.1f})")
            else:
                checks.append(f"⚠️ RSI extremo ({rsi:.1f})")
                if rsi > 70:
                    risks.append("RSI sobrecomprado (>70)")
                else:
                    risks.append("RSI sobrevendido (<30)")
            
            if signal.signal_type.value in ['SPOT', 'FUTURES_LONG']:
                if current_price > ema20 > ema50 > ema200:
                    score += 30
                    checks.append("✅ Tendência de alta forte")
                    opportunities.append("Alinhamento perfeito de EMAs")
                elif current_price > ema50:
                    score += 20
                    checks.append("✅ Tendência de alta moderada")
                elif current_price > ema200:
                    score += 10
                    checks.append("⚠️ Tendência fraca")
                else:
                    checks.append("❌ Sem tendência de alta")
                    risks.append("Preço abaixo de EMAs chave")
            else:
                if current_price < ema20 < ema50 < ema200:
                    score += 30
                    checks.append("✅ Tendência de baixa forte")
                    opportunities.append("Alinhamento perfeito para SHORT")
                elif current_price < ema50:
                    score += 20
                    checks.append("✅ Tendência de baixa moderada")
                else:
                    checks.append("❌ Sem tendência de baixa")
                    risks.append("Preço acima de EMAs - arriscado para SHORT")
            
            if macd_hist > 0:
                score += 20
                checks.append("✅ MACD positivo")
            elif abs(macd_hist) < 0.01:
                score += 10
                checks.append("⚪ MACD neutro")
            else:
                checks.append("⚠️ MACD negativo")
            
            avg_volume = np.mean(volume[-20:])
            volume_ratio = volume[-1] / avg_volume if avg_volume > 0 else 0
            
            if volume_ratio > 1.5:
                score += 20
                checks.append(f"✅ Volume acima da média ({volume_ratio:.1f}x)")
                opportunities.append("Volume forte confirma movimento")
            elif volume_ratio > 1.0:
                score += 10
                checks.append(f"✅ Volume adequado ({volume_ratio:.1f}x)")
            else:
                checks.append(f"⚠️ Volume baixo ({volume_ratio:.1f}x)")
                risks.append("Volume abaixo da média")
            
            status = "APROVADO" if score >= 70 else "REPROVADO" if score < 50 else "NEUTRO"
            
            return {
                'score': score,
                'status': status,
                'rsi': float(rsi),
                'ema20': float(ema20),
                'ema50': float(ema50),
                'ema200': float(ema200),
                'macd_histogram': float(macd_hist),
                'volume_ratio': float(volume_ratio),
                'current_price': float(current_price),
                'checks': checks,
                'risks': risks,
                'opportunities': opportunities
            }
        
        except Exception as e:
            self.logger.error(f"Erro na validação técnica: {e}")
            return self._error_result(str(e))
    
    def _calculate_rsi(self, prices: np.ndarray, period: int = 14) -> float:
        deltas = np.diff(prices)
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return float(rsi)
    
    def _calculate_ema(self, prices: np.ndarray, period: int) -> float:
        if len(prices) < period:
            return float(np.mean(prices))
        
        multiplier = 2 / (period + 1)
        ema = np.mean(prices[:period])
        
        for price in prices[period:]:
            ema = (price - ema) * multiplier + ema
        
        return float(ema)
    
    def _calculate_macd(self, prices: np.ndarray) -> float:
        ema12 = self._calculate_ema(prices, 12)
        ema26 = self._calculate_ema(prices, 26)
        macd_line = ema12 - ema26
        
        macd_values = []
        for i in range(26, len(prices)):
            ema12_i = self._calculate_ema(prices[:i+1], 12)
            ema26_i = self._calculate_ema(prices[:i+1], 26)
            macd_values.append(ema12_i - ema26_i)
        
        if len(macd_values) < 9:
            return 0.0
        
        signal_line = self._calculate_ema(np.array(macd_values), 9)
        histogram = macd_line - signal_line
        
        return float(histogram)
    
    def _error_result(self, error: str) -> Dict:
        return {
            'score': 0,
            'status': 'ERRO',
            'error': error,
            'rsi': 0.0,
            'ema20': 0.0,
            'ema50': 0.0,
            'ema200': 0.0,
            'macd_histogram': 0.0,
            'volume_ratio': 0.0,
            'current_price': 0.0,
            'checks': [],
            'risks': [f"Erro técnico: {error}"],
            'opportunities': []
        }
