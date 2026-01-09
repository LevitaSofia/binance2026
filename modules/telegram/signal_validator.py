from dataclasses import dataclass
from typing import Dict, List
from enum import Enum
import logging
import ccxt

from modules.validators.technical_validator import TechnicalValidator
from modules.validators.market_validator import MarketValidator
from modules.validators.risk_validator import RiskValidator


class ValidationDecision(Enum):
    EXECUTAR = "EXECUTAR"
    CONFIRMAR = "CONFIRMAR"
    REJEITAR = "REJEITAR"


@dataclass
class ValidationResult:
    decision: ValidationDecision
    final_score: int
    
    technical_score: int
    market_score: int
    risk_score: int
    gpt_score: int
    
    technical_details: Dict
    market_details: Dict
    risk_details: Dict
    gpt_details: Dict
    
    all_risks: List[str]
    all_opportunities: List[str]
    all_checks: List[str]
    
    recommendation: str
    
    def __str__(self):
        return f"""
╔══════════════════════════════════════════════════════════════
║ 📊 RESULTADO DA VALIDAÇÃO MULTI-CAMADA
╠══════════════════════════════════════════════════════════════
║ 
║ 🎯 DECISÃO FINAL: {self.decision.value}
║ 📈 SCORE TOTAL: {self.final_score}/100
║
╠══════════════════════════════════════════════════════════════
║ 📋 SCORES POR CAMADA:
║
║   1️⃣ Técnico:  {self.technical_score}/100 ({self.technical_details.get('status', 'N/A')})
║   2️⃣ Mercado:  {self.market_score}/100 ({self.market_details.get('status', 'N/A')})
║   3️⃣ Risco:    {self.risk_score}/100 ({self.risk_details.get('status', 'N/A')})
║   4️⃣ GPT-4o:   {self.gpt_score}/100 ({self.gpt_details.get('confidence', 'N/A')})
║
╠══════════════════════════════════════════════════════════════
║ ✅ CHECKS APROVADOS ({len(self.all_checks)}):
{chr(10).join([f'║   • {c}' for c in self.all_checks[:5]])}
{f'║   ... e mais {len(self.all_checks) - 5}' if len(self.all_checks) > 5 else ''}
║
║ ⚠️ RISCOS IDENTIFICADOS ({len(self.all_risks)}):
{chr(10).join([f'║   • {r}' for r in self.all_risks[:5]])}
{f'║   ... e mais {len(self.all_risks) - 5}' if len(self.all_risks) > 5 else ''}
║
║ 🚀 OPORTUNIDADES ({len(self.all_opportunities)}):
{chr(10).join([f'║   • {o}' for o in self.all_opportunities[:5]])}
{f'║   ... e mais {len(self.all_opportunities) - 5}' if len(self.all_opportunities) > 5 else ''}
║
╠══════════════════════════════════════════════════════════════
║ 💡 RECOMENDAÇÃO:
║ {self.recommendation}
╚══════════════════════════════════════════════════════════════
"""


class SignalValidator:
    
    def __init__(self, exchange: ccxt.Exchange, account_balance: float = 100.0, gpt_validator=None):
        self.exchange = exchange
        self.account_balance = account_balance
        self.logger = logging.getLogger(__name__)
        
        self.technical_validator = TechnicalValidator(exchange)
        self.market_validator = MarketValidator(exchange)
        self.risk_validator = RiskValidator()
        self.gpt_validator = gpt_validator
        
        self.weights = {
            'technical': 0.30,
            'market': 0.25,
            'risk': 0.25,
            'gpt': 0.20
        }
        
        self.thresholds = {
            'auto_execute': 85,
            'manual_confirm': 70,
            'reject': 70
        }
    
    def validate(self, signal) -> ValidationResult:
        self.logger.info(f"🔍 Iniciando validação multi-camada para {signal.symbol}")
        
        if not signal.valid:
            return self._create_reject_result(
                signal, 
                f"Sinal inválido: {signal.error_message}"
            )
        
        tech_result = self.technical_validator.validate(signal)
        tech_score = tech_result.get('score', 0)
        self.logger.info(f"  ✅ Técnico: {tech_score}/100")
        
        market_result = self.market_validator.validate(signal)
        market_score = market_result.get('score', 0)
        self.logger.info(f"  ✅ Mercado: {market_score}/100")
        
        risk_result = self.risk_validator.validate(signal, self.account_balance)
        risk_score = risk_result.get('score', 0)
        self.logger.info(f"  ✅ Risco: {risk_score}/100")
        
        gpt_score = 0
        gpt_result = {'score': 0, 'confidence': 'N/A', 'reasoning': '', 'risks': [], 'opportunities': []}
        
        if self.gpt_validator:
            try:
                signal_data = self._signal_to_dict(signal)
                market_context = {
                    'technical': tech_result,
                    'market': market_result,
                    'risk': risk_result
                }
                gpt_validation = self.gpt_validator.validate_signal(signal_data, market_context)
                gpt_score = gpt_validation.get('score', 0)
                gpt_result = gpt_validation
                self.logger.info(f"  ✅ GPT-4o: {gpt_score}/100")
            except Exception as e:
                self.logger.warning(f"  ⚠️ GPT-4o indisponível: {e}")
                gpt_score = 50
        else:
            self.logger.info("  ⚪ GPT-4o: Não configurado")
            gpt_score = 50
        
        final_score = int(
            tech_score * self.weights['technical'] +
            market_score * self.weights['market'] +
            risk_score * self.weights['risk'] +
            gpt_score * self.weights['gpt']
        )
        
        all_checks = []
        all_checks.extend(tech_result.get('checks', []))
        all_checks.extend(market_result.get('checks', []))
        all_checks.extend(risk_result.get('checks', []))
        
        all_risks = []
        all_risks.extend(tech_result.get('risks', []))
        all_risks.extend(market_result.get('risks', []))
        all_risks.extend(risk_result.get('risks', []))
        all_risks.extend(gpt_result.get('risks', []))
        
        all_opportunities = []
        all_opportunities.extend(tech_result.get('opportunities', []))
        all_opportunities.extend(market_result.get('opportunities', []))
        all_opportunities.extend(risk_result.get('opportunities', []))
        all_opportunities.extend(gpt_result.get('opportunities', []))
        
        if final_score >= self.thresholds['auto_execute']:
            decision = ValidationDecision.EXECUTAR
            recommendation = f"✅ SETUP EXCELENTE! Score {final_score}/100. Executar automaticamente."
        elif final_score >= self.thresholds['manual_confirm']:
            decision = ValidationDecision.CONFIRMAR
            recommendation = f"⚠️ Setup moderado. Score {final_score}/100. Requer confirmação manual."
        else:
            decision = ValidationDecision.REJEITAR
            recommendation = f"❌ Setup fraco. Score {final_score}/100. Não recomendado."
        
        return ValidationResult(
            decision=decision,
            final_score=final_score,
            technical_score=tech_score,
            market_score=market_score,
            risk_score=risk_score,
            gpt_score=gpt_score,
            technical_details=tech_result,
            market_details=market_result,
            risk_details=risk_result,
            gpt_details=gpt_result,
            all_risks=list(set(all_risks)),
            all_opportunities=list(set(all_opportunities)),
            all_checks=list(set(all_checks)),
            recommendation=recommendation
        )
    
    def _signal_to_dict(self, signal) -> Dict:
        return {
            'symbol': signal.symbol,
            'direction': signal.signal_type.value,
            'current_price': signal.current_price,
            'entry_min': signal.entry_min,
            'entry_max': signal.entry_max,
            'stop_loss': signal.stop_loss,
            'targets': [
                {
                    'price': t.price,
                    'percent': t.percent,
                    'profit': t.profit_percent
                } for t in signal.targets
            ],
            'risk_reward': signal.risk_reward,
            'risk_percent': signal.risk_percent,
            'allocation': signal.allocation_percent,
            'leverage': signal.leverage,
            'explanation': signal.explanation
        }
    
    def _create_reject_result(self, signal, reason: str) -> ValidationResult:
        return ValidationResult(
            decision=ValidationDecision.REJEITAR,
            final_score=0,
            technical_score=0,
            market_score=0,
            risk_score=0,
            gpt_score=0,
            technical_details={},
            market_details={},
            risk_details={},
            gpt_details={},
            all_risks=[reason],
            all_opportunities=[],
            all_checks=[],
            recommendation=f"❌ {reason}"
        )
