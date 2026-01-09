"""
GPT-4o SIGNAL VALIDATOR - Validação Inteligente de Sinais
Usa GPT-4o para validar sinais de trading com raciocínio avançado

Autor: Sandra Quantum Pro V2
Data: 2026-01-08
"""

import openai
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class GPTSignalValidator:
    """
    Validador de sinais usando GPT-4o
    
    ANALISA:
    - Qualidade técnica do setup
    - Risk/Reward ratio
    - Contexto de mercado
    - Confluência com indicadores internos
    - Riscos não mencionados
    
    RETORNA:
    - Score 0-100
    - Decisão: EXECUTAR | AGUARDAR | REJEITAR
    - Raciocínio detalhado
    - Lista de riscos e oportunidades
    """
    
    def __init__(self, api_key, model='gpt-4o-mini'):
        """
        Args:
            api_key (str): OpenAI API Key
            model (str): Modelo GPT (gpt-4o ou gpt-4o-mini)
        """
        openai.api_key = api_key
        self.model = model
        self.logger = logger
        
        # Thresholds
        self.auto_execute_threshold = 85
        self.manual_confirm_threshold = 70
    
    def validate_signal(self, signal_data, market_context):
        """
        Valida um sinal de trading usando GPT-4o
        
        Args:
            signal_data (dict): Dados do sinal parseado
            market_context (dict): Contexto do mercado atual
        
        Returns:
            {
                'score': 0-100,
                'decision': 'EXECUTAR' | 'AGUARDAR' | 'REJEITAR',
                'reasoning': str,
                'risks': [str],
                'opportunities': [str],
                'confidence': 'ALTA' | 'MÉDIA' | 'BAIXA',
                'timestamp': datetime
            }
        """
        try:
            self.logger.info(f"GPT Validator: Validando {signal_data.get('symbol')} {signal_data.get('direction')}...")
            
            # Construir prompt
            prompt = self._build_validation_prompt(signal_data, market_context)
            
            # Chamar GPT-4o
            response = openai.ChatCompletion.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": self._get_system_prompt()
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.3,  # Baixa temperatura para respostas consistentes
                response_format={"type": "json_object"},
                timeout=30
            )
            
            # Parsear resposta
            result = json.loads(response.choices[0].message.content)
            
            # Adicionar timestamp
            result['timestamp'] = datetime.now().isoformat()
            
            # Log
            self.logger.info(f"GPT Score: {result.get('score')}/100 - {result.get('decision')}")
            self.logger.info(f"Raciocínio: {result.get('reasoning', '')[:200]}...")
            
            return result
        
        except Exception as e:
            self.logger.error(f"Erro ao validar com GPT: {e}")
            return self._fallback_validation(signal_data, market_context, error=str(e))
    
    def _get_system_prompt(self):
        """Prompt do sistema para o GPT"""
        return """Você é um especialista em análise técnica e fundamentalista de criptomoedas com 10+ anos de experiência.

Sua função é avaliar sinais de trading recebidos e determinar se devem ser executados.

CRITÉRIOS DE AVALIAÇÃO:
1. Qualidade do setup técnico (confluência de indicadores)
2. Risk/Reward ratio (R:R ideal > 2:1)
3. Contexto de mercado (tendência BTC, Fear & Greed, volatilidade)
4. Clareza e fundamentação da análise
5. Alinhamento com indicadores internos (HILO, RSI, ADX, EMA200)
6. Gestão de risco (stop loss adequado, alavancagem razoável)

RESPONDA EM JSON ESTRITO:
{
    "score": 0-100,
    "decision": "EXECUTAR" ou "AGUARDAR" ou "REJEITAR",
    "reasoning": "Explicação detalhada em 2-4 frases",
    "risks": ["risco1", "risco2", "risco3"],
    "opportunities": ["oportunidade1", "oportunidade2"],
    "confidence": "ALTA" ou "MÉDIA" ou "BAIXA"
}

REGRAS:
- Seja CONSERVADOR. Em caso de dúvida, prefira AGUARDAR.
- Score 85-100 = EXECUTAR (setup excepcional)
- Score 70-84 = AGUARDAR (pedir confirmação manual)
- Score 0-69 = REJEITAR (setup fraco ou arriscado)
- Considere SEMPRE o contexto do BTC (se BTC cai, altcoins seguem)
- Alavancagem > 10x = risco extremo
- R:R < 2:1 = evitar

SEJA OBJETIVO E DIRETO."""
    
    def _build_validation_prompt(self, signal, context):
        """Constrói prompt de validação"""
        # Formatar targets
        targets_str = ', '.join([f'${t:.2f}' for t in signal.get('targets', [])])
        
        # Formatar R:R
        rr = signal.get('risk_reward', 0)
        rr_str = f"{rr:.2f}:1" if rr else "N/A"
        
        return f"""
SINAL DE TRADING RECEBIDO:

Moeda: {signal.get('symbol')}
Direção: {signal.get('direction')}
Entrada: ${signal.get('entry_min', 0):.2f} - ${signal.get('entry_max', 0):.2f}
Stop Loss: ${signal.get('stop_loss', 0):.2f}
Targets: {targets_str}
Risk/Reward: {rr_str}
Alavancagem: {signal.get('leverage', 1)}x
Alocação: {signal.get('allocation', 3)}%

Explicação do Analista:
{signal.get('explanation', 'Não fornecida')}

---

CONTEXTO DO MERCADO ATUAL:

Preço atual {signal.get('symbol')}: ${context.get('current_price', 0):.2f}
BTC: ${context.get('btc_price', 0):.2f} ({context.get('btc_change_24h', 0):+.2f}% 24h)
Fear & Greed Index: {context.get('fear_greed', 50)}/100
Tendência BTC (1h): {context.get('btc_trend', 'NEUTRO')}
Volatilidade BTC: {context.get('btc_volatility', 'NORMAL')}

Indicadores Internos ({signal.get('symbol')}):
- RSI: {context.get('rsi', 0):.1f}
- EMA200: ${context.get('ema200', 0):.2f}
- ADX: {context.get('adx', 0):.1f}
- HILO Status: {context.get('hilo_status', 'N/A')}
- Volume 24h: ${context.get('volume_24h', 0):,.0f}

---

PERGUNTAS CRÍTICAS:
1. O setup técnico é sólido? Há confluência de indicadores?
2. O R:R de {rr_str} compensa o risco?
3. O contexto de mercado favorece essa operação (BTC, Fear & Greed)?
4. Há riscos não mencionados pelo analista?
5. A alavancagem de {signal.get('leverage')}x é adequada?
6. Você executaria esse trade com seu próprio dinheiro?

Retorne sua análise em JSON conforme o formato especificado.
"""
    
    def _fallback_validation(self, signal, context, error=None):
        """Validação fallback caso GPT falhe"""
        self.logger.warning(f"Usando validação fallback (GPT falhou: {error})")
        
        # Validação básica por regras
        score = 50  # Neutro
        risks = []
        opportunities = []
        
        # Check R:R
        rr = signal.get('risk_reward', 0)
        if rr >= 2.5:
            score += 20
            opportunities.append(f"Excelente R:R ({rr:.2f}:1)")
        elif rr >= 2.0:
            score += 10
            opportunities.append(f"Bom R:R ({rr:.2f}:1)")
        elif rr < 1.5:
            score -= 20
            risks.append(f"R:R muito baixo ({rr:.2f}:1)")
        
        # Check alavancagem
        leverage = signal.get('leverage', 1)
        if leverage > 20:
            score -= 30
            risks.append(f"Alavancagem muito alta ({leverage}x)")
        elif leverage > 10:
            score -= 15
            risks.append(f"Alavancagem elevada ({leverage}x)")
        
        # Check BTC
        btc_change = context.get('btc_change_24h', 0)
        if btc_change < -5:
            score -= 20
            risks.append(f"BTC em queda forte ({btc_change:.2f}%)")
        elif btc_change > 5:
            score += 10
            opportunities.append(f"BTC em alta ({btc_change:.2f}%)")
        
        # Check Fear & Greed
        fear_greed = context.get('fear_greed', 50)
        if fear_greed < 20:
            risks.append("Medo extremo no mercado")
            score -= 10
        elif fear_greed > 80:
            risks.append("Ganância extrema - possível topo")
            score -= 15
        
        # Decisão
        if score >= self.auto_execute_threshold:
            decision = 'EXECUTAR'
            confidence = 'ALTA'
        elif score >= self.manual_confirm_threshold:
            decision = 'AGUARDAR'
            confidence = 'MÉDIA'
        else:
            decision = 'REJEITAR'
            confidence = 'BAIXA'
        
        return {
            'score': max(0, min(100, score)),
            'decision': decision,
            'reasoning': f"Validação automática (GPT indisponível). Score baseado em R:R, alavancagem e contexto BTC.",
            'risks': risks if risks else ['Sem GPT, validação limitada'],
            'opportunities': opportunities if opportunities else ['Análise superficial sem IA'],
            'confidence': confidence,
            'fallback': True,
            'error': error,
            'timestamp': datetime.now().isoformat()
        }
    
    def format_validation_message(self, signal, validation):
        """
        Formata resultado da validação para Telegram
        
        Args:
            signal (dict): Dados do sinal
            validation (dict): Resultado da validação
        
        Returns:
            str: Mensagem formatada
        """
        emoji_decision = {
            'EXECUTAR': '✅',
            'AGUARDAR': '⚠️',
            'REJEITAR': '❌'
        }
        
        emoji = emoji_decision.get(validation['decision'], '⚪')
        
        msg = f"""
{emoji} VALIDAÇÃO GPT-4o COMPLETA

🪙 Moeda: {signal['symbol']}
📍 Direção: {signal['direction']}

📊 ANÁLISE DO SINAL:
   Entrada: ${signal['entry_min']:.2f} - ${signal['entry_max']:.2f}
   Stop Loss: ${signal['stop_loss']:.2f}
   R:R: {signal['risk_reward']:.2f}:1
   Alavancagem: {signal['leverage']}x

🧠 SCORE GPT: {validation['score']}/100

{emoji} DECISÃO: {validation['decision']}

💭 RACIOCÍNIO:
{validation['reasoning']}

⚠️ RISCOS IDENTIFICADOS:
"""
        
        for risk in validation.get('risks', []):
            msg += f"   • {risk}\n"
        
        msg += "\n✨ OPORTUNIDADES:\n"
        for opp in validation.get('opportunities', []):
            msg += f"   • {opp}\n"
        
        msg += f"\n🎯 CONFIANÇA: {validation['confidence']}"
        
        if validation.get('fallback'):
            msg += "\n\n⚠️ Validação automática (GPT temporariamente indisponível)"
        
        return msg.strip()
