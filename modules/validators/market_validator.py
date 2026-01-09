import ccxt
import requests
from typing import Dict
import logging


class MarketValidator:
    
    def __init__(self, exchange: ccxt.Exchange):
        self.exchange = exchange
        self.logger = logging.getLogger(__name__)
    
    def validate(self, signal) -> Dict:
        try:
            btc_ticker = self.exchange.fetch_ticker('BTC/USDT')
            btc_price = btc_ticker['last']
            btc_change_24h = btc_ticker['percentage']
            
            btc_candles = self.exchange.fetch_ohlcv('BTC/USDT', '1h', limit=4)
            btc_1h_change = ((btc_candles[-1][4] - btc_candles[0][4]) / btc_candles[0][4]) * 100
            
            if btc_1h_change > 1:
                btc_trend = 'ALTA'
            elif btc_1h_change < -1:
                btc_trend = 'BAIXA'
            else:
                btc_trend = 'NEUTRO'
            
            fear_greed = self._get_fear_greed_index()
            
            ticker = self.exchange.fetch_ticker(signal.symbol)
            volume_24h = ticker.get('quoteVolume', 0)
            moeda_change_24h = ticker.get('percentage', 0)
            
            score = 0
            checks = []
            risks = []
            opportunities = []
            
            if btc_change_24h > -2:
                score += 30
                checks.append(f"✅ BTC estável ({btc_change_24h:+.2f}%)")
            elif btc_change_24h > -5:
                score += 15
                checks.append(f"⚠️ BTC em queda leve ({btc_change_24h:+.2f}%)")
                risks.append("BTC pode arrastar altcoins")
            else:
                checks.append(f"❌ BTC em queda forte ({btc_change_24h:+.2f}%)")
                risks.append("BTC em pânico - evitar trades")
            
            if 20 <= fear_greed <= 40:
                score += 25
                checks.append(f"✅ Fear & Greed em zona de compra ({fear_greed})")
                opportunities.append("Medo = oportunidade histórica")
            elif 40 < fear_greed <= 60:
                score += 15
                checks.append(f"✅ Fear & Greed neutro ({fear_greed})")
            elif fear_greed > 75:
                score += 5
                checks.append(f"⚠️ Fear & Greed em ganância ({fear_greed})")
                risks.append("Ganância extrema - possível topo")
            else:
                score += 10
                checks.append(f"⚪ Fear & Greed: {fear_greed}")
            
            if volume_24h > 10_000_000:
                score += 25
                checks.append(f"✅ Liquidez alta (${volume_24h/1e6:.1f}M)")
            elif volume_24h > 1_000_000:
                score += 15
                checks.append(f"✅ Liquidez adequada (${volume_24h/1e6:.1f}M)")
            elif volume_24h > 100_000:
                score += 5
                checks.append(f"⚠️ Liquidez baixa (${volume_24h/1e6:.1f}M)")
                risks.append("Baixa liquidez = alto risco de slippage")
            else:
                checks.append(f"❌ Liquidez muito baixa (${volume_24h/1e6:.1f}M)")
                risks.append("LIQUIDEZ CRÍTICA - alto risco")
            
            if btc_change_24h < 0 and moeda_change_24h > 0:
                score += 20
                opportunities.append("Moeda mostrando força relativa")
            elif btc_change_24h > 0 and moeda_change_24h > btc_change_24h:
                score += 10
                opportunities.append("Moeda superando BTC")
            
            status = "FAVORÁVEL" if score >= 70 else "DESFAVORÁVEL" if score < 50 else "NEUTRO"
            
            liquidity = 'ALTA' if volume_24h > 10e6 else 'MÉDIA' if volume_24h > 1e6 else 'BAIXA'
            
            return {
                'score': score,
                'status': status,
                'context': {
                    'btc_price': btc_price,
                    'btc_change_24h': btc_change_24h,
                    'btc_trend': btc_trend,
                    'fear_greed': fear_greed,
                    'volume_24h': volume_24h,
                    'liquidity': liquidity,
                    'moeda_change_24h': moeda_change_24h
                },
                'checks': checks,
                'risks': risks,
                'opportunities': opportunities
            }
        
        except Exception as e:
            self.logger.error(f"Erro na validação de mercado: {e}")
            return self._error_result(str(e))
    
    def _get_fear_greed_index(self) -> int:
        try:
            response = requests.get('https://api.alternative.me/fng/', timeout=5)
            if response.status_code == 200:
                data = response.json()
                return int(data['data'][0]['value'])
        except Exception as e:
            self.logger.warning(f"Falha ao buscar Fear & Greed: {e}")
        
        return 50
    
    def _error_result(self, error: str) -> Dict:
        return {
            'score': 0,
            'status': 'ERRO',
            'error': error,
            'context': {
                'btc_price': 0.0,
                'btc_change_24h': 0.0,
                'btc_trend': 'DESCONHECIDO',
                'fear_greed': 50,
                'volume_24h': 0.0,
                'liquidity': 'DESCONHECIDA',
                'moeda_change_24h': 0.0
            },
            'checks': [],
            'risks': [f"Erro de mercado: {error}"],
            'opportunities': []
        }
