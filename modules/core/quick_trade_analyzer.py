import ccxt
import logging
from typing import Dict, Tuple
from dataclasses import dataclass
from enum import Enum


class QuickTradeDirection(Enum):
    LONG = "LONG"
    SHORT = "SHORT"


@dataclass
class QuickTradeAnalysis:
    symbol: str
    direction: QuickTradeDirection
    current_price: float
    
    score: int
    decision: str
    
    technical: Dict
    market: Dict
    recommendation: str
    
    can_execute: bool
    reasons: list


class QuickTradeAnalyzer:
    
    def __init__(self, exchange: ccxt.Exchange):
        self.exchange = exchange
        self.logger = logging.getLogger(__name__)
    
    def analyze(self, symbol: str, direction: str) -> QuickTradeAnalysis:
        self.logger.info(f"🔍 Analisando quick trade: {direction.upper()} {symbol}")
        
        try:
            if not symbol.endswith('USDT'):
                symbol = f"{symbol.upper()}/USDT"
            else:
                if '/' not in symbol:
                    symbol = symbol.replace('USDT', '/USDT')
            
            direction_enum = QuickTradeDirection.LONG if direction.upper() == 'LONG' else QuickTradeDirection.SHORT
            
            ticker = self.exchange.fetch_ticker(symbol)
            current_price = ticker['last']
            change_24h = ticker.get('percentage', 0)
            volume_24h = ticker.get('quoteVolume', 0)
            
            candles = self.exchange.fetch_ohlcv(symbol, '1h', limit=250)
            if len(candles) < 50:
                return self._error_result(symbol, direction_enum, "Dados insuficientes")
            
            close = [c[4] for c in candles]
            high = [c[2] for c in candles]
            low = [c[3] for c in candles]
            volume = [c[5] for c in candles]
            
            rsi = self._calculate_rsi(close)
            ema20 = self._calculate_ema(close, 20)
            ema50 = self._calculate_ema(close, 50)
            ema200 = self._calculate_ema(close, 200)
            
            hilo_high = max(high[-10:])
            hilo_low = min(low[-10:])
            hilo_mid = (hilo_high + hilo_low) / 2
            
            avg_volume = sum(volume[-20:]) / 20
            volume_ratio = volume[-1] / avg_volume if avg_volume > 0 else 0
            
            score = 0
            checks = []
            risks = []
            
            if direction_enum == QuickTradeDirection.LONG:
                if current_price > ema200:
                    score += 30
                    checks.append(f"✅ Preço acima EMA200 (${ema200:.4f})")
                else:
                    risks.append(f"Preço abaixo EMA200 - tendência baixista")
                
                if current_price > hilo_mid:
                    score += 20
                    checks.append(f"✅ HILO verde (acima ${hilo_mid:.4f})")
                else:
                    risks.append("HILO vermelho - sem força compradora")
                
                if 30 <= rsi <= 60:
                    score += 25
                    checks.append(f"✅ RSI neutro ({rsi:.1f})")
                elif rsi > 70:
                    score += 5
                    risks.append(f"RSI sobrecomprado ({rsi:.1f})")
                else:
                    score += 15
                    checks.append(f"⚠️ RSI baixo ({rsi:.1f})")
            
            else:
                if current_price < ema200:
                    score += 30
                    checks.append(f"✅ Preço abaixo EMA200 (${ema200:.4f})")
                else:
                    risks.append(f"Preço acima EMA200 - tendência altista")
                
                if current_price < hilo_mid:
                    score += 20
                    checks.append(f"✅ HILO vermelho (abaixo ${hilo_mid:.4f})")
                else:
                    risks.append("HILO verde - sem força vendedora")
                
                if 40 <= rsi <= 70:
                    score += 25
                    checks.append(f"✅ RSI neutro ({rsi:.1f})")
                elif rsi < 30:
                    score += 5
                    risks.append(f"RSI sobrevendido ({rsi:.1f})")
                else:
                    score += 15
                    checks.append(f"⚠️ RSI alto ({rsi:.1f})")
            
            if volume_ratio > 1.5:
                score += 15
                checks.append(f"✅ Volume forte ({volume_ratio:.1f}x)")
            elif volume_ratio > 1.0:
                score += 10
                checks.append(f"✅ Volume adequado ({volume_ratio:.1f}x)")
            else:
                risks.append(f"Volume baixo ({volume_ratio:.1f}x)")
            
            if volume_24h > 5_000_000:
                score += 10
                checks.append(f"✅ Liquidez alta (${volume_24h/1e6:.1f}M)")
            elif volume_24h > 1_000_000:
                score += 5
                checks.append(f"⚠️ Liquidez média (${volume_24h/1e6:.1f}M)")
            else:
                risks.append(f"Liquidez baixa (${volume_24h/1e6:.1f}M)")
            
            can_execute = score >= 70
            
            if can_execute:
                decision = "✅ EXECUTAR"
                recommendation = f"Setup aprovado! Score {score}/100. Pode entrar {direction_enum.value}."
            elif score >= 50:
                decision = "⚠️ CONFIRMAR"
                recommendation = f"Setup moderado. Score {score}/100. Requer confirmação manual."
            else:
                decision = "❌ REJEITAR"
                recommendation = f"Setup fraco. Score {score}/100. Não recomendado."
            
            return QuickTradeAnalysis(
                symbol=symbol,
                direction=direction_enum,
                current_price=current_price,
                score=score,
                decision=decision,
                technical={
                    'rsi': rsi,
                    'ema20': ema20,
                    'ema50': ema50,
                    'ema200': ema200,
                    'hilo_mid': hilo_mid,
                    'volume_ratio': volume_ratio,
                    'change_24h': change_24h
                },
                market={
                    'volume_24h': volume_24h,
                    'liquidity': 'ALTA' if volume_24h > 5e6 else 'MÉDIA' if volume_24h > 1e6 else 'BAIXA'
                },
                recommendation=recommendation,
                can_execute=can_execute,
                reasons=checks + risks
            )
        
        except Exception as e:
            self.logger.error(f"Erro ao analisar {symbol}: {e}")
            return self._error_result(symbol, QuickTradeDirection.LONG, str(e))
    
    def _calculate_rsi(self, prices, period=14):
        deltas = [prices[i] - prices[i-1] for i in range(1, len(prices))]
        gains = [d if d > 0 else 0 for d in deltas]
        losses = [-d if d < 0 else 0 for d in deltas]
        
        avg_gain = sum(gains[-period:]) / period
        avg_loss = sum(losses[-period:]) / period
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def _calculate_ema(self, prices, period):
        if len(prices) < period:
            return sum(prices) / len(prices)
        
        multiplier = 2 / (period + 1)
        ema = sum(prices[:period]) / period
        
        for price in prices[period:]:
            ema = (price - ema) * multiplier + ema
        
        return ema
    
    def _error_result(self, symbol, direction, error):
        return QuickTradeAnalysis(
            symbol=symbol,
            direction=direction,
            current_price=0.0,
            score=0,
            decision="❌ ERRO",
            technical={},
            market={},
            recommendation=f"Erro: {error}",
            can_execute=False,
            reasons=[f"Erro: {error}"]
        )
