"""
TELEGRAM SIGNAL PARSER - Extração de Sinais de Trading
Parser automático para mensagens de sinais do Telegram

Autor: Sandra Quantum Pro V2
Data: 2026-01-08
"""

import re
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class TelegramSignalParser:
    """
    Parser de sinais de trading recebidos via Telegram
    
    EXTRAI:
    - Moeda (BTC/USDT, ETH/USDT, etc.)
    - Direção (LONG/SHORT)
    - Preço de entrada (faixa mín-máx)
    - Targets (Take Profit)
    - Stop Loss
    - Alavancagem
    - Alocação de capital
    - Explicação do analista
    - Link TradingView
    """
    
    def __init__(self):
        self.logger = logger
    
    def parse_signal(self, message):
        """
        Extrai informações estruturadas de mensagem de sinal
        
        Args:
            message (str): Mensagem bruta do Telegram
        
        Returns:
            {
                'symbol': str,           # Ex: 'BTC/USDT'
                'direction': str,        # 'LONG' | 'SHORT'
                'entry_min': float,
                'entry_max': float,
                'leverage': int,
                'targets': [float],      # Lista de TPs
                'target_percents': [int],# % a vender em cada TP
                'stop_loss': float,
                'risk_reward': float,
                'allocation': float,     # % da banca
                'explanation': str,
                'chart_link': str,
                'timestamp': datetime,
                'valid': bool
            }
        """
        try:
            self.logger.info("Telegram Parser: Processando mensagem...")
            
            # ========================================
            # 1. EXTRAIR SÍMBOLO (MOEDA)
            # ========================================
            symbol = self._extract_symbol(message)
            
            # ========================================
            # 2. EXTRAIR DIREÇÃO (LONG/SHORT)
            # ========================================
            direction = self._extract_direction(message)
            
            # ========================================
            # 3. EXTRAIR PREÇO DE ENTRADA
            # ========================================
            entry_min, entry_max = self._extract_entry_price(message)
            
            # ========================================
            # 4. EXTRAIR ALAVANCAGEM
            # ========================================
            leverage = self._extract_leverage(message)
            
            # ========================================
            # 5. EXTRAIR TARGETS (TAKE PROFIT)
            # ========================================
            targets, target_percents = self._extract_targets(message)
            
            # ========================================
            # 6. EXTRAIR STOP LOSS
            # ========================================
            stop_loss = self._extract_stop_loss(message)
            
            # ========================================
            # 7. EXTRAIR ALOCAÇÃO DE CAPITAL
            # ========================================
            allocation = self._extract_allocation(message)
            
            # ========================================
            # 8. EXTRAIR LINK TRADINGVIEW
            # ========================================
            chart_link = self._extract_chart_link(message)
            
            # ========================================
            # 9. EXTRAIR EXPLICAÇÃO
            # ========================================
            explanation = self._extract_explanation(message)
            
            # ========================================
            # 10. CALCULAR RISK/REWARD
            # ========================================
            risk_reward = self._calculate_risk_reward(entry_min, stop_loss, targets)
            
            # ========================================
            # VALIDAÇÃO
            # ========================================
            valid = all([
                symbol is not None,
                entry_min is not None,
                stop_loss is not None,
                len(targets) > 0
            ])
            
            resultado = {
                'symbol': symbol,
                'direction': direction,
                'entry_min': entry_min,
                'entry_max': entry_max,
                'leverage': leverage,
                'targets': targets,
                'target_percents': target_percents,
                'stop_loss': stop_loss,
                'risk_reward': risk_reward,
                'allocation': allocation,
                'explanation': explanation,
                'chart_link': chart_link,
                'timestamp': datetime.now(),
                'valid': valid,
                'raw_message': message
            }
            
            if valid:
                self.logger.info(f"✅ Sinal parseado: {symbol} {direction} @ {entry_min}-{entry_max}")
            else:
                self.logger.warning(f"❌ Parsing incompleto: {resultado}")
            
            return resultado
        
        except Exception as e:
            self.logger.error(f"Erro ao parsear sinal: {e}")
            return {
                'valid': False,
                'error': str(e),
                'raw_message': message
            }
    
    def _extract_symbol(self, message):
        """Extrai símbolo da moeda (ex: BTCUSDT → BTC/USDT)"""
        # Padrão: BTCUSDT, BTC/USDT, BTC-USDT
        match = re.search(r'\b([A-Z]{2,10})(?:USDT|/USDT|-USDT)\b', message, re.IGNORECASE)
        if match:
            base = match.group(1).upper()
            return f"{base}/USDT"
        return None
    
    def _extract_direction(self, message):
        """Extrai direção (LONG/SHORT)"""
        msg_upper = message.upper()
        if 'LONG' in msg_upper:
            return 'LONG'
        elif 'SHORT' in msg_upper:
            return 'SHORT'
        return 'LONG'  # Padrão
    
    def _extract_entry_price(self, message):
        """Extrai faixa de preço de entrada"""
        # Padrão: "compra: 90500 - 91500" ou "entrada: 0.39 - 0.40"
        patterns = [
            r'(?:compra|entrada|entry):\s*(\d+\.?\d*)\s*-\s*(\d+\.?\d*)',
            r'(?:buy|enter)\s+(?:between|at)?\s*(\d+\.?\d*)\s*-\s*(\d+\.?\d*)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, message, re.IGNORECASE)
            if match:
                entry_min = float(match.group(1))
                entry_max = float(match.group(2))
                return entry_min, entry_max
        
        # Fallback: apenas um preço
        match = re.search(r'(?:compra|entrada|entry):\s*(\d+\.?\d*)', message, re.IGNORECASE)
        if match:
            price = float(match.group(1))
            return price, price
        
        return None, None
    
    def _extract_leverage(self, message):
        """Extrai alavancagem"""
        match = re.search(r'(?:alavancagem|leverage):\s*(\d+)', message, re.IGNORECASE)
        if match:
            return int(match.group(1))
        return 1  # Padrão: sem alavancagem
    
    def _extract_targets(self, message):
        """Extrai targets (TPs) e percentuais"""
        targets = []
        target_percents = []
        
        # Padrão: "1ª Zona de venda: 92900 - Vender 25%"
        pattern = r'(\d+)ª?\s+(?:zona|target|tp).*?:\s*(\d+\.?\d*)\s*-?\s*(?:vender|sell)?\s*(\d+)\s*%'
        
        matches = re.finditer(pattern, message, re.IGNORECASE)
        for match in matches:
            price = float(match.group(2))
            percent = int(match.group(3))
            targets.append(price)
            target_percents.append(percent)
        
        # Se não encontrou, tentar padrão simples: TP1: 92900
        if not targets:
            pattern2 = r'(?:tp|target)\s*(\d+)\s*:?\s*(\d+\.?\d*)'
            matches2 = re.finditer(pattern2, message, re.IGNORECASE)
            for match in matches2:
                price = float(match.group(2))
                targets.append(price)
                # Distribuir igualmente se não especificado
                target_percents.append(100 // max(1, len(list(re.finditer(pattern2, message, re.IGNORECASE)))))
        
        return targets, target_percents
    
    def _extract_stop_loss(self, message):
        """Extrai Stop Loss"""
        # Padrão: "Stoploss: 88900" ou "SL: 88900"
        patterns = [
            r'(?:stoploss|stop\s*loss|sl):\s*(\d+\.?\d*)',
            r'(?:stop|sl)\s+(?:at|@)?\s*(\d+\.?\d*)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, message, re.IGNORECASE)
            if match:
                return float(match.group(1))
        
        return None
    
    def _extract_allocation(self, message):
        """Extrai % de alocação de capital"""
        # Padrão: "patrimônio: 3 %"
        match = re.search(r'(?:patrimônio|alocação|allocation):\s*(\d+\.?\d*)\s*%', message, re.IGNORECASE)
        if match:
            return float(match.group(1))
        return 3.0  # Padrão: 3%
    
    def _extract_chart_link(self, message):
        """Extrai link do TradingView"""
        match = re.search(r'(https://(?:www\.)?tradingview\.com/[^\s]+)', message, re.IGNORECASE)
        if match:
            return match.group(1)
        return None
    
    def _extract_explanation(self, message):
        """Extrai explicação do analista"""
        # Padrão: "Explicação do Trade: ..."
        match = re.search(r'(?:explicação|explanation|análise)(?:\s+do\s+trade)?:\s*(.+?)(?=🔗|$)', message, re.IGNORECASE | re.DOTALL)
        if match:
            explanation = match.group(1).strip()
            # Limitar a 500 caracteres
            return explanation[:500]
        return ""
    
    def _calculate_risk_reward(self, entry, stop_loss, targets):
        """Calcula Risk/Reward ratio"""
        if not entry or not stop_loss or not targets:
            return None
        
        risco = abs(entry - stop_loss)
        if risco == 0:
            return None
        
        # Usar primeiro target
        recompensa = abs(targets[0] - entry)
        
        return round(recompensa / risco, 2)
    
    def validate_signal_quality(self, signal):
        """
        Valida qualidade do sinal parseado
        
        Returns:
            {
                'quality_score': 0-100,
                'issues': [str],
                'recommendations': [str]
            }
        """
        if not signal.get('valid'):
            return {
                'quality_score': 0,
                'issues': ['Parsing falhou'],
                'recommendations': ['Verificar formato da mensagem']
            }
        
        issues = []
        recommendations = []
        score = 100
        
        # Check 1: Risk/Reward
        rr = signal.get('risk_reward', 0)
        if rr < 1.5:
            issues.append(f"R:R muito baixo ({rr:.2f}:1)")
            recommendations.append("Evitar trades com R:R < 2:1")
            score -= 30
        
        # Check 2: Alavancagem alta
        leverage = signal.get('leverage', 1)
        if leverage > 20:
            issues.append(f"Alavancagem muito alta ({leverage}x)")
            recommendations.append("Reduzir alavancagem para < 10x")
            score -= 20
        
        # Check 3: Sem explicação
        if not signal.get('explanation'):
            issues.append("Sem explicação do setup")
            recommendations.append("Preferir sinais com análise detalhada")
            score -= 15
        
        # Check 4: Sem gráfico
        if not signal.get('chart_link'):
            issues.append("Sem link do gráfico")
            recommendations.append("Verificar gráfico manualmente")
            score -= 10
        
        # Check 5: Múltiplos targets
        if len(signal.get('targets', [])) < 2:
            issues.append("Apenas 1 target (sem parciais)")
            recommendations.append("Considerar adicionar TPs parciais")
            score -= 10
        
        return {
            'quality_score': max(0, score),
            'issues': issues,
            'recommendations': recommendations
        }
