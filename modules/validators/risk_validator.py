from typing import Dict
import logging


class RiskValidator:
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def validate(self, signal, account_balance: float = 100.0) -> Dict:
        try:
            score = 0
            checks = []
            risks = []
            opportunities = []
            
            rr = signal.risk_reward
            if rr >= 3:
                score += 35
                checks.append(f"✅ R:R excelente ({rr:.2f}:1)")
                opportunities.append("R:R permite perder mais vezes e ainda lucrar")
            elif rr >= 2:
                score += 30
                checks.append(f"✅ R:R bom ({rr:.2f}:1)")
            elif rr >= 1.5:
                score += 20
                checks.append(f"⚠️ R:R aceitável ({rr:.2f}:1)")
            else:
                score += 5
                checks.append(f"❌ R:R ruim ({rr:.2f}:1)")
                risks.append("R:R < 1.5 não compensa risco")
            
            stop_pct = signal.risk_percent
            if stop_pct <= 10:
                score += 30
                checks.append(f"✅ Stop Loss conservador ({stop_pct:.2f}%)")
            elif stop_pct <= 20:
                score += 20
                checks.append(f"✅ Stop Loss aceitável ({stop_pct:.2f}%)")
            elif stop_pct <= 30:
                score += 10
                checks.append(f"⚠️ Stop Loss largo ({stop_pct:.2f}%)")
                risks.append("Stop > 20% pode causar grandes perdas")
            else:
                score += 5
                checks.append(f"❌ Stop Loss muito largo ({stop_pct:.2f}%)")
                risks.append("STOP CRÍTICO - risco de perda severa")
            
            allocation = signal.allocation_percent
            if allocation <= 5:
                score += 20
                checks.append(f"✅ Alocação conservadora ({allocation}%)")
            elif allocation <= 10:
                score += 15
                checks.append(f"✅ Alocação moderada ({allocation}%)")
            elif allocation <= 20:
                score += 10
                checks.append(f"⚠️ Alocação agressiva ({allocation}%)")
                risks.append("Alocação alta aumenta risco de drawdown")
            else:
                score += 5
                checks.append(f"❌ Alocação muito alta ({allocation}%)")
                risks.append("ALOCAÇÃO CRÍTICA - risco excessivo")
            
            win_rate = 0.60
            kelly = (win_rate * rr - (1 - win_rate)) / rr if rr > 0 else 0
            kelly_pct = kelly * 100
            
            if 0 < kelly_pct <= 15:
                score += 15
                checks.append(f"✅ Kelly Criterion adequado ({kelly_pct:.1f}%)")
                if kelly_pct > allocation:
                    opportunities.append(f"Kelly sugere até {kelly_pct:.1f}% de alocação")
            elif kelly_pct > 15:
                score += 10
                checks.append(f"⚠️ Kelly alto ({kelly_pct:.1f}%)")
                if allocation < kelly_pct:
                    opportunities.append("Alocação conservadora vs Kelly")
            elif kelly_pct <= 0:
                checks.append(f"❌ Kelly negativo ({kelly_pct:.1f}%)")
                risks.append("Kelly negativo indica setup desfavorável")
            
            position_size_usd = (account_balance * allocation) / 100
            risk_usd = (position_size_usd * stop_pct) / 100
            
            if risk_usd > account_balance * 0.02:
                risks.append(f"Risco por trade (${risk_usd:.2f}) > 2% da conta")
            
            status = "ACEITÁVEL" if score >= 70 else "ALTO_RISCO" if score < 50 else "MODERADO"
            
            return {
                'score': score,
                'status': status,
                'risk_reward': rr,
                'risk_percent': stop_pct,
                'kelly_criterion': kelly_pct,
                'position_size_usd': position_size_usd,
                'risk_usd': risk_usd,
                'risk_per_trade_pct': (risk_usd / account_balance) * 100 if account_balance > 0 else 0,
                'checks': checks,
                'risks': risks,
                'opportunities': opportunities
            }
        
        except Exception as e:
            self.logger.error(f"Erro na validação de risco: {e}")
            return self._error_result(str(e))
    
    def _error_result(self, error: str) -> Dict:
        return {
            'score': 0,
            'status': 'ERRO',
            'error': error,
            'risk_reward': 0.0,
            'risk_percent': 0.0,
            'kelly_criterion': 0.0,
            'position_size_usd': 0.0,
            'risk_usd': 0.0,
            'risk_per_trade_pct': 0.0,
            'checks': [],
            'risks': [f"Erro de risco: {error}"],
            'opportunities': []
        }
