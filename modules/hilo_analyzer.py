"""
HILO ACTIVATOR - Detector de Início/Fim de Tendências
Sistema que identifica cruzamentos HILO antes da multidão

Autor: Sandra Quantum Pro V2
Data: 2026-01-08
"""

import numpy as np
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class HiloActivator:
    """
    HILO Activator - Indicador de Tendência
    
    FUNCIONAMENTO:
    - HILO High: Máxima dos últimos N períodos
    - HILO Low: Mínima dos últimos N períodos
    - HILO Mid: (High + Low) / 2
    
    SINAL:
    - Verde: Preço > HILO Mid (tendência de alta)
    - Vermelho: Preço < HILO Mid (tendência de baixa)
    
    CRUZAMENTO:
    - Para CIMA: Início da SUBIDA 🚀
    - Para BAIXO: Início da DESCIDA 📉
    """
    
    def __init__(self, period=10):
        """
        Args:
            period (int): Número de candles para calcular HILO
        """
        self.period = period
        self.last_color = {}  # Armazena última cor por símbolo
    
    def calculate(self, symbol, candles):
        """
        Calcula HILO Activator e detecta cruzamentos
        
        Args:
            symbol (str): Moeda (ex: 'BTC/USDT')
            candles (list): Lista de candles OHLCV
        
        Returns:
            {
                'hilo_high': float,
                'hilo_low': float,
                'hilo_mid': float,
                'color': 'verde' | 'vermelho',
                'cruzamento': 'SUBIDA' | 'DESCIDA' | None,
                'forca_tendencia': 0-100,
                'distancia_pct': float,
                'preco_atual': float,
                'valido': bool
            }
        """
        try:
            if len(candles) < self.period:
                logger.warning(f"HILO: {symbol} - Candles insuficientes ({len(candles)}/{self.period})")
                return self._resultado_invalido()
            
            # Extrair dados dos últimos N candles
            recent_candles = candles[-self.period:]
            highs = [c[2] for c in recent_candles]  # High
            lows = [c[3] for c in recent_candles]   # Low
            
            # Preço atual e anterior
            current_price = candles[-1][4]  # Close atual
            previous_price = candles[-2][4] if len(candles) >= 2 else current_price
            
            # Calcular HILO
            hilo_high = max(highs)
            hilo_low = min(lows)
            hilo_mid = (hilo_high + hilo_low) / 2
            
            # Determinar cor atual
            color_atual = 'verde' if current_price > hilo_mid else 'vermelho'
            
            # Determinar cor anterior (para detectar cruzamento)
            color_anterior = 'verde' if previous_price > hilo_mid else 'vermelho'
            
            # Detectar cruzamento
            cruzamento = None
            if color_atual == 'verde' and color_anterior == 'vermelho':
                cruzamento = 'SUBIDA'
                logger.info(f"🚀 HILO: {symbol} - CRUZAMENTO PARA SUBIDA detectado!")
            elif color_atual == 'vermelho' and color_anterior == 'verde':
                cruzamento = 'DESCIDA'
                logger.info(f"📉 HILO: {symbol} - CRUZAMENTO PARA DESCIDA detectado!")
            
            # Força da tendência (% distância do preço ao HILO Mid)
            distancia_pct = ((current_price - hilo_mid) / hilo_mid) * 100
            forca = abs(distancia_pct)
            
            # Atualizar histórico
            self.last_color[symbol] = color_atual
            
            resultado = {
                'hilo_high': round(hilo_high, 8),
                'hilo_low': round(hilo_low, 8),
                'hilo_mid': round(hilo_mid, 8),
                'color': color_atual,
                'cruzamento': cruzamento,
                'forca_tendencia': round(forca, 2),
                'distancia_pct': round(distancia_pct, 2),
                'preco_atual': round(current_price, 8),
                'valido': True,
                'timestamp': datetime.now().isoformat()
            }
            
            if cruzamento:
                logger.info(f"HILO {symbol}: {resultado}")
            
            return resultado
        
        except Exception as e:
            logger.error(f"HILO: Erro ao calcular {symbol}: {e}")
            return self._resultado_invalido()
    
    def _resultado_invalido(self):
        """Retorna resultado inválido"""
        return {
            'valido': False,
            'color': None,
            'cruzamento': None,
            'forca_tendencia': 0,
            'distancia_pct': 0
        }
    
    def get_stop_loss_hilo(self, resultado, direction='LONG'):
        """
        Calcula Stop Loss baseado em HILO
        
        Args:
            resultado (dict): Resultado do cálculo HILO
            direction (str): 'LONG' ou 'SHORT'
        
        Returns:
            float: Preço do Stop Loss
        """
        if not resultado.get('valido'):
            return None
        
        if direction == 'LONG':
            # Stop abaixo do HILO Low
            stop = resultado['hilo_low']
        else:
            # Stop acima do HILO High
            stop = resultado['hilo_high']
        
        return round(stop, 8)
    
    def check_trailing_stop(self, symbol, candles, entry_price, direction='LONG'):
        """
        Verifica se deve mover Trailing Stop baseado em HILO
        
        Args:
            symbol (str): Moeda
            candles (list): Candles atualizados
            entry_price (float): Preço de entrada
            direction (str): 'LONG' ou 'SHORT'
        
        Returns:
            {
                'mover_stop': bool,
                'novo_stop': float,
                'motivo': str
            }
        """
        resultado = self.calculate(symbol, candles)
        
        if not resultado['valido']:
            return {'mover_stop': False}
        
        if direction == 'LONG':
            # Se HILO ainda está verde, subir stop para HILO Low
            if resultado['color'] == 'verde':
                novo_stop = resultado['hilo_low']
                lucro_atual = ((resultado['preco_atual'] - entry_price) / entry_price) * 100
                
                if lucro_atual > 1.0:  # Só move stop se já tem lucro > 1%
                    return {
                        'mover_stop': True,
                        'novo_stop': novo_stop,
                        'motivo': f'HILO verde - Lucro {lucro_atual:.2f}%'
                    }
            
            # Se cruzou para vermelho, fechar posição
            if resultado['cruzamento'] == 'DESCIDA':
                return {
                    'mover_stop': True,
                    'novo_stop': resultado['preco_atual'],  # Fechar no mercado
                    'motivo': 'HILO cruzou para DESCIDA - Fechar posição'
                }
        
        return {'mover_stop': False}


class HiloEnhanced(HiloActivator):
    """
    Versão melhorada do HILO com filtros adicionais
    Compatível com TRADING_MODE=HILO_ENHANCED no .env
    """
    
    def __init__(self, config):
        """
        Args:
            config (dict): Configurações do .env
        """
        period = int(config.get('HILO_PERIOD', 10))
        super().__init__(period)
        
        self.rsi_max = float(config.get('HILO_RSI_MAX', 65))
        self.volume_min = float(config.get('HILO_VOLUME_MIN', 1.0))
        self.adx_min = float(config.get('HILO_ADX_MIN', 15))
        self.adx_max = float(config.get('HILO_ADX_MAX', 60))
        self.filters_required = int(config.get('HILO_FILTERS_REQUIRED', 2))
        self.stop_use_mid = config.get('HILO_STOP_USE_MID', 'true').lower() == 'true'
        self.verbose = config.get('HILO_VERBOSE_LOGGING', 'true').lower() == 'true'
    
    def validate_entry(self, symbol, hilo_result, rsi, adx, volume_ratio):
        """
        Valida entrada com filtros adicionais
        
        Args:
            symbol (str): Moeda
            hilo_result (dict): Resultado do cálculo HILO
            rsi (float): RSI atual
            adx (float): ADX atual
            volume_ratio (float): Razão de volume (atual/média)
        
        Returns:
            {
                'aprovado': bool,
                'score': 0-100,
                'filtros_passou': int,
                'motivos': [str]
            }
        """
        if not hilo_result.get('valido') or not hilo_result.get('cruzamento'):
            return {
                'aprovado': False,
                'score': 0,
                'filtros_passou': 0,
                'motivos': ['Sem cruzamento HILO']
            }
        
        filtros = []
        motivos = []
        
        # FILTRO 1: RSI não sobrecomprado
        if rsi <= self.rsi_max:
            filtros.append(True)
            motivos.append(f'✅ RSI {rsi:.1f} <= {self.rsi_max}')
        else:
            filtros.append(False)
            motivos.append(f'❌ RSI {rsi:.1f} > {self.rsi_max}')
        
        # FILTRO 2: Volume adequado
        if volume_ratio >= self.volume_min:
            filtros.append(True)
            motivos.append(f'✅ Volume {volume_ratio:.2f}x >= {self.volume_min}x')
        else:
            filtros.append(False)
            motivos.append(f'❌ Volume {volume_ratio:.2f}x < {self.volume_min}x')
        
        # FILTRO 3: ADX na faixa ideal
        if self.adx_min <= adx <= self.adx_max:
            filtros.append(True)
            motivos.append(f'✅ ADX {adx:.1f} na faixa [{self.adx_min}-{self.adx_max}]')
        else:
            filtros.append(False)
            motivos.append(f'❌ ADX {adx:.1f} fora da faixa')
        
        filtros_passou = sum(filtros)
        score = (filtros_passou / len(filtros)) * 100
        
        aprovado = filtros_passou >= self.filters_required
        
        if self.verbose:
            logger.info(f"HILO Enhanced {symbol}: {filtros_passou}/{len(filtros)} filtros - {'APROVADO' if aprovado else 'REJEITADO'}")
            for motivo in motivos:
                logger.info(f"  {motivo}")
        
        return {
            'aprovado': aprovado,
            'score': round(score, 2),
            'filtros_passou': filtros_passou,
            'filtros_total': len(filtros),
            'motivos': motivos
        }
