"""
MARKET CONTEXT - Contexto de Mercado em Tempo Real
Coleta dados de mercado para validação de sinais

Autor: Sandra Quantum Pro V2
Data: 2026-01-08
"""

import ccxt
import requests
import logging
from datetime import datetime
import numpy as np

logger = logging.getLogger(__name__)


class MarketContext:
    """
    Coleta e organiza contexto do mercado para validação de sinais
    
    DADOS COLETADOS:
    - Preço atual da moeda
    - BTC: preço, variação 24h, tendência 1h
    - Fear & Greed Index
    - Indicadores técnicos (RSI, ADX, EMA200)
    - HILO status
    - Volume 24h
    """
    
    def __init__(self, exchange, config):
        """
        Args:
            exchange (ccxt.Exchange): Instância da exchange
            config (dict): Configurações do .env
        """
        self.exchange = exchange
        self.config = config
        self.logger = logger
    
    def get_context(self, symbol):
        """
        Coleta contexto completo do mercado
        
        Args:
            symbol (str): Moeda (ex: 'BTC/USDT')
        
        Returns:
            {
                'current_price': float,
                'btc_price': float,
                'btc_change_24h': float,
                'btc_trend': 'ALTA' | 'BAIXA' | 'NEUTRO',
                'btc_volatility': 'ALTA' | 'MÉDIA' | 'BAIXA',
                'fear_greed': int,
                'rsi': float,
                'ema200': float,
                'adx': float,
                'hilo_status': str,
                'volume_24h': float,
                'timestamp': datetime
            }
        """
        try:
            self.logger.info(f"Market Context: Coletando dados para {symbol}...")
            
            context = {}
            
            # ========================================
            # 1. PREÇO ATUAL DA MOEDA
            # ========================================
            ticker = self.exchange.fetch_ticker(symbol)
            context['current_price'] = ticker['last']
            context['volume_24h'] = ticker.get('quoteVolume', 0)
            
            # ========================================
            # 2. DADOS DO BTC
            # ========================================
            if symbol != 'BTC/USDT':
                btc_ticker = self.exchange.fetch_ticker('BTC/USDT')
                context['btc_price'] = btc_ticker['last']
                context['btc_change_24h'] = btc_ticker.get('percentage', 0)
                
                # Tendência BTC (1h)
                context['btc_trend'] = self._get_btc_trend()
                context['btc_volatility'] = self._get_btc_volatility()
            else:
                context['btc_price'] = context['current_price']
                context['btc_change_24h'] = ticker.get('percentage', 0)
                context['btc_trend'] = 'NEUTRO'
                context['btc_volatility'] = 'NORMAL'
            
            # ========================================
            # 3. FEAR & GREED INDEX
            # ========================================
            context['fear_greed'] = self._get_fear_greed_index()
            
            # ========================================
            # 4. INDICADORES TÉCNICOS
            # ========================================
            candles = self.exchange.fetch_ohlcv(symbol, '1h', limit=250)
            
            context['rsi'] = self._calculate_rsi(candles)
            context['ema200'] = self._calculate_ema(candles, 200)
            context['adx'] = self._calculate_adx(candles)
            
            # ========================================
            # 5. HILO STATUS
            # ========================================
            # Será preenchido externamente pelo HiloAnalyzer
            context['hilo_status'] = 'N/A'
            
            context['timestamp'] = datetime.now().isoformat()
            
            self.logger.info(f"Context {symbol}: Preço ${context['current_price']:.2f}, BTC {context['btc_change_24h']:+.2f}%")
            
            return context
        
        except Exception as e:
            self.logger.error(f"Erro ao coletar contexto: {e}")
            return self._default_context(symbol)
    
    def _get_btc_trend(self):
        """Determina tendência do BTC (última 1h)"""
        try:
            candles = self.exchange.fetch_ohlcv('BTC/USDT', '15m', limit=4)
            
            price_inicio = candles[0][4]  # Close do primeiro candle
            price_atual = candles[-1][4]  # Close do último candle
            
            change_pct = ((price_atual - price_inicio) / price_inicio) * 100
            
            if change_pct > 0.5:
                return 'ALTA'
            elif change_pct < -0.5:
                return 'BAIXA'
            else:
                return 'NEUTRO'
        
        except Exception as e:
            self.logger.warning(f"Erro ao calcular tendência BTC: {e}")
            return 'NEUTRO'
    
    def _get_btc_volatility(self):
        """Calcula volatilidade do BTC (ATR%)"""
        try:
            candles = self.exchange.fetch_ohlcv('BTC/USDT', '1h', limit=50)
            
            highs = [c[2] for c in candles]
            lows = [c[3] for c in candles]
            closes = [c[4] for c in candles]
            
            # ATR simplificado
            ranges = [(h - l) for h, l in zip(highs, lows)]
            atr = np.mean(ranges[-14:])  # ATR 14 períodos
            
            current_price = closes[-1]
            atr_pct = (atr / current_price) * 100
            
            if atr_pct > 3.0:
                return 'ALTA'
            elif atr_pct > 1.5:
                return 'MÉDIA'
            else:
                return 'BAIXA'
        
        except Exception as e:
            self.logger.warning(f"Erro ao calcular volatilidade BTC: {e}")
            return 'NORMAL'
    
    def _get_fear_greed_index(self):
        """Busca Fear & Greed Index"""
        try:
            url = "https://api.alternative.me/fng/?limit=1"
            response = requests.get(url, timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                value = int(data['data'][0]['value'])
                return value
            else:
                self.logger.warning("Fear & Greed API falhou")
                return 50  # Neutro
        
        except Exception as e:
            self.logger.warning(f"Erro ao buscar Fear & Greed: {e}")
            return 50  # Neutro
    
    def _calculate_rsi(self, candles, period=14):
        """Calcula RSI"""
        try:
            closes = [c[4] for c in candles]
            
            if len(closes) < period + 1:
                return 50.0
            
            deltas = np.diff(closes)
            gains = np.where(deltas > 0, deltas, 0)
            losses = np.where(deltas < 0, -deltas, 0)
            
            avg_gain = np.mean(gains[-period:])
            avg_loss = np.mean(losses[-period:])
            
            if avg_loss == 0:
                return 100.0
            
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))
            
            return round(rsi, 2)
        
        except Exception as e:
            self.logger.warning(f"Erro ao calcular RSI: {e}")
            return 50.0
    
    def _calculate_ema(self, candles, period):
        """Calcula EMA"""
        try:
            closes = [c[4] for c in candles]
            
            if len(closes) < period:
                return closes[-1] if closes else 0
            
            ema = closes[0]
            multiplier = 2 / (period + 1)
            
            for price in closes[1:]:
                ema = (price - ema) * multiplier + ema
            
            return round(ema, 8)
        
        except Exception as e:
            self.logger.warning(f"Erro ao calcular EMA: {e}")
            return 0
    
    def _calculate_adx(self, candles, period=14):
        """Calcula ADX simplificado"""
        try:
            if len(candles) < period + 1:
                return 20.0
            
            highs = [c[2] for c in candles]
            lows = [c[3] for c in candles]
            
            # +DM e -DM
            plus_dm = []
            minus_dm = []
            
            for i in range(1, len(highs)):
                high_diff = highs[i] - highs[i-1]
                low_diff = lows[i-1] - lows[i]
                
                if high_diff > low_diff and high_diff > 0:
                    plus_dm.append(high_diff)
                else:
                    plus_dm.append(0)
                
                if low_diff > high_diff and low_diff > 0:
                    minus_dm.append(low_diff)
                else:
                    minus_dm.append(0)
            
            # Média dos últimos N períodos
            avg_plus = np.mean(plus_dm[-period:])
            avg_minus = np.mean(minus_dm[-period:])
            
            # ADX simplificado
            dx = abs(avg_plus - avg_minus) / (avg_plus + avg_minus + 0.0001) * 100
            adx = dx  # Simplificação (não é exatamente ADX, mas serve como proxy)
            
            return round(adx, 2)
        
        except Exception as e:
            self.logger.warning(f"Erro ao calcular ADX: {e}")
            return 20.0
    
    def _default_context(self, symbol):
        """Retorna contexto padrão em caso de erro"""
        return {
            'current_price': 0,
            'btc_price': 0,
            'btc_change_24h': 0,
            'btc_trend': 'NEUTRO',
            'btc_volatility': 'NORMAL',
            'fear_greed': 50,
            'rsi': 50,
            'ema200': 0,
            'adx': 20,
            'hilo_status': 'N/A',
            'volume_24h': 0,
            'timestamp': datetime.now().isoformat(),
            'error': True
        }
