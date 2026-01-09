"""
SISTEMA MULTI-PORTA - Validação em 4 Camadas
Sistema de confirmação múltipla para entradas de alta qualidade

Autor: Sandra Quantum Pro V2
Data: 2026-01-08
"""

import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class MultiPorta:
    """
    Sistema de Multi-Confirmação (4 Portas)
    
    PORTA 1: TENDÊNCIA CONFIRMADA (Obrigatória)
      - HILO Verde (preço > HILO Mid)
      - Preço acima EMA200
      - ADX > 20
    
    PORTA 2: PULLBACK SAUDÁVEL
      - RSI entre 40-55 (não sobrecomprado)
    
    PORTA 3: CONFLUÊNCIA FIBONACCI
      - Score Fibonacci > 50%
    
    PORTA 4: ML CONFIDENCE
      - Probabilidade ML > 60%
    
    DECISÃO:
      - 4/4 portas = FORTE
      - 3/4 portas + Porta 1 = MÉDIO
      - 2/4 portas + Porta 1 = FRACO
      - Sem Porta 1 = REJEITAR
    """
    
    def __init__(self, config):
        """
        Args:
            config (dict): Configurações do .env
        """
        self.enabled = config.get('MULTI_PORTA_ENABLED', 'true').lower() == 'true'
        self.min_score = float(config.get('MULTI_PORTA_MIN_SCORE', 75))
        self.porta1_obrigatoria = config.get('PORTA1_OBRIGATORIA', 'true').lower() == 'true'
        
        # Thresholds das portas
        self.adx_min = float(config.get('MIN_ADX', 20))
        self.rsi_min = float(config.get('MULTI_PORTA_RSI_MIN', 40))
        self.rsi_max = float(config.get('MULTI_PORTA_RSI_MAX', 55))
        self.fib_min = float(config.get('MULTI_PORTA_FIB_MIN', 50))
        self.ml_min = float(config.get('ML_MIN_CONFIDENCE', 60))
    
    def verificar_portas(self, dados):
        """
        Verifica status das 4 portas de confirmação
        
        Args:
            dados (dict): {
                'symbol': str,
                'price': float,
                'hilo': dict (resultado do HiloActivator),
                'ema200': float,
                'rsi': float,
                'adx': float,
                'fib_score': float,
                'ml_prob': float
            }
        
        Returns:
            {
                'porta1': bool,
                'porta2': bool,
                'porta3': bool,
                'porta4': bool,
                'portas_abertas': int,
                'score_total': 0-100,
                'decisao': 'FORTE' | 'MÉDIO' | 'FRACO' | 'REJEITAR',
                'detalhes': [str],
                'aprovado': bool
            }
        """
        if not self.enabled:
            logger.warning("Multi-Porta DESABILITADO no .env")
            return self._resultado_bypass(dados)
        
        symbol = dados.get('symbol', 'UNKNOWN')
        portas = {}
        detalhes = []
        
        # ========================================
        # PORTA 1: TENDÊNCIA CONFIRMADA
        # ========================================
        hilo = dados.get('hilo', {})
        price = dados.get('price', 0)
        ema200 = dados.get('ema200', 0)
        adx = dados.get('adx', 0)
        
        porta1_checks = []
        
        # Check 1.1: HILO Verde
        hilo_verde = hilo.get('color') == 'verde' and hilo.get('valido')
        porta1_checks.append(hilo_verde)
        if hilo_verde:
            detalhes.append(f"  ✅ HILO Verde (preço {price:.4f} > {hilo.get('hilo_mid', 0):.4f})")
        else:
            detalhes.append(f"  ❌ HILO Vermelho ou inválido")
        
        # Check 1.2: Preço acima EMA200
        acima_ema200 = price > ema200 if ema200 > 0 else False
        porta1_checks.append(acima_ema200)
        if acima_ema200:
            pct_acima = ((price - ema200) / ema200) * 100
            detalhes.append(f"  ✅ Preço {pct_acima:+.2f}% acima EMA200")
        else:
            detalhes.append(f"  ❌ Preço abaixo EMA200")
        
        # Check 1.3: ADX > threshold
        adx_ok = adx >= self.adx_min
        porta1_checks.append(adx_ok)
        if adx_ok:
            detalhes.append(f"  ✅ ADX {adx:.1f} > {self.adx_min}")
        else:
            detalhes.append(f"  ❌ ADX {adx:.1f} < {self.adx_min}")
        
        # PORTA 1: Todos os checks devem passar
        portas['porta1'] = all(porta1_checks)
        
        # ========================================
        # PORTA 2: PULLBACK SAUDÁVEL
        # ========================================
        rsi = dados.get('rsi', 0)
        portas['porta2'] = self.rsi_min <= rsi <= self.rsi_max
        
        if portas['porta2']:
            detalhes.append(f"  ✅ RSI {rsi:.1f} na zona ideal ({self.rsi_min}-{self.rsi_max})")
        else:
            detalhes.append(f"  ❌ RSI {rsi:.1f} fora da zona ideal")
        
        # ========================================
        # PORTA 3: CONFLUÊNCIA FIBONACCI
        # ========================================
        fib_score = dados.get('fib_score', 0)
        portas['porta3'] = fib_score >= self.fib_min
        
        if portas['porta3']:
            detalhes.append(f"  ✅ Fibonacci {fib_score:.1f}% > {self.fib_min}%")
        else:
            detalhes.append(f"  ❌ Fibonacci {fib_score:.1f}% < {self.fib_min}%")
        
        # ========================================
        # PORTA 4: ML CONFIDENCE
        # ========================================
        ml_prob = dados.get('ml_prob', 0)
        portas['porta4'] = ml_prob >= self.ml_min
        
        if portas['porta4']:
            detalhes.append(f"  ✅ ML {ml_prob:.1f}% > {self.ml_min}%")
        else:
            detalhes.append(f"  ❌ ML {ml_prob:.1f}% < {self.ml_min}%")
        
        # ========================================
        # CÁLCULO DO SCORE E DECISÃO
        # ========================================
        portas_abertas = sum([
            portas['porta1'],
            portas['porta2'],
            portas['porta3'],
            portas['porta4']
        ])
        
        # Score ponderado (Porta 1 mais importante)
        score = (
            portas['porta1'] * 35 +  # Tendência é crítica
            portas['porta2'] * 25 +
            portas['porta3'] * 25 +
            portas['porta4'] * 15
        )
        
        # Decisão
        if portas_abertas == 4:
            decisao = 'FORTE'
        elif portas_abertas == 3 and portas['porta1']:
            decisao = 'MÉDIO'
        elif portas_abertas >= 2 and portas['porta1']:
            decisao = 'FRACO'
        else:
            decisao = 'REJEITAR'
        
        # Verificar se atinge score mínimo
        aprovado = score >= self.min_score and (portas['porta1'] or not self.porta1_obrigatoria)
        
        # Log
        logger.info(f"Multi-Porta {symbol}: {portas_abertas}/4 portas - Score {score:.0f} - {decisao}")
        for detalhe in detalhes:
            logger.info(detalhe)
        
        return {
            'porta1': portas['porta1'],
            'porta2': portas['porta2'],
            'porta3': portas['porta3'],
            'porta4': portas['porta4'],
            'portas_abertas': portas_abertas,
            'score_total': round(score, 2),
            'decisao': decisao,
            'detalhes': detalhes,
            'aprovado': aprovado,
            'timestamp': datetime.now().isoformat()
        }
    
    def _resultado_bypass(self, dados):
        """Retorna resultado neutro quando Multi-Porta está desabilitado"""
        return {
            'porta1': True,
            'porta2': True,
            'porta3': True,
            'porta4': True,
            'portas_abertas': 4,
            'score_total': 100,
            'decisao': 'BYPASS',
            'detalhes': ['Multi-Porta DESABILITADO - Bypass ativo'],
            'aprovado': True
        }
    
    def gerar_mensagem_telegram(self, symbol, resultado, hilo_data, price):
        """
        Gera mensagem formatada para Telegram
        
        Args:
            symbol (str): Moeda
            resultado (dict): Resultado do verificar_portas()
            hilo_data (dict): Dados do HILO
            price (float): Preço atual
        
        Returns:
            str: Mensagem formatada
        """
        emoji_decisao = {
            'FORTE': '🟢',
            'MÉDIO': '🟡',
            'FRACO': '🟠',
            'REJEITAR': '🔴'
        }
        
        emoji = emoji_decisao.get(resultado['decisao'], '⚪')
        
        msg = f"""
{emoji} MULTI-PORTA {symbol}

🎯 Decisão: {resultado['decisao']}
📊 Score: {resultado['score_total']:.0f}/100
🚪 Portas: {resultado['portas_abertas']}/4 abertas

📈 HILO:
   Preço: ${price:.4f}
   HILO Mid: ${hilo_data.get('hilo_mid', 0):.4f}
   Cor: {hilo_data.get('color', 'N/A').upper()}
   Força: {hilo_data.get('forca_tendencia', 0):.2f}%

✅ STATUS DAS PORTAS:
"""
        
        # Adicionar detalhes das portas
        for detalhe in resultado['detalhes']:
            msg += detalhe + "\n"
        
        return msg.strip()
