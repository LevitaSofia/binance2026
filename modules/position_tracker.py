"""
Position Tracker - Rastreia posições abertas para evitar duplicatas
"""

import json
import os
import logging
from datetime import datetime
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class PositionTracker:
    
    def __init__(self, storage_file: str = 'data/open_positions.json'):
        self.storage_file = storage_file
        self.positions: Dict = {}
        
        # Criar diretório data se não existir
        os.makedirs(os.path.dirname(storage_file), exist_ok=True)
        
        # Carregar posições existentes
        self.load()
    
    def load(self):
        """Carrega posições do arquivo"""
        try:
            if os.path.exists(self.storage_file):
                with open(self.storage_file, 'r') as f:
                    self.positions = json.load(f)
                logger.info(f"📂 {len(self.positions)} posições carregadas de {self.storage_file}")
            else:
                self.positions = {}
                logger.info("📂 Nenhuma posição anterior encontrada")
        except Exception as e:
            logger.error(f"❌ Erro ao carregar posições: {e}")
            self.positions = {}
    
    def save(self):
        """Salva posições no arquivo"""
        try:
            with open(self.storage_file, 'w') as f:
                json.dump(self.positions, f, indent=2)
            logger.debug(f"💾 Posições salvas: {len(self.positions)}")
        except Exception as e:
            logger.error(f"❌ Erro ao salvar posições: {e}")
    
    def add_position(self, symbol: str, order_id: str, side: str, 
                     entry_price: float, amount: float, 
                     stop_price: Optional[float] = None, 
                     tp_price: Optional[float] = None):
        """Adiciona nova posição"""
        # Normalizar para formato Futures (com :USDT)
        if ':USDT' not in symbol:
            symbol = f"{symbol}:USDT"
        
        self.positions[symbol] = {
            'order_id': order_id,
            'side': side,
            'entry_price': entry_price,
            'amount': amount,
            'stop_price': stop_price,
            'tp_price': tp_price,
            'opened_at': datetime.now().isoformat(),
            'status': 'OPEN'
        }
        self.save()
        logger.info(f"✅ Posição registrada: {symbol} {side} @ ${entry_price}")
    
    def has_position(self, symbol: str) -> bool:
        """Verifica se existe posição aberta para o símbolo"""
        # Aceitar BTC/USDT ou BTC/USDT:USDT
        symbol_base = symbol.replace(':USDT', '')
        symbol_futures = f"{symbol_base}:USDT"
        
        return (
            (symbol_base in self.positions and self.positions[symbol_base].get('status') == 'OPEN') or
            (symbol_futures in self.positions and self.positions[symbol_futures].get('status') == 'OPEN')
        )
    
    def get_position(self, symbol: str) -> Optional[Dict]:
        """Retorna dados da posição se existir"""
        return self.positions.get(symbol)
    
    def close_position(self, symbol: str):
        """Marca posição como fechada"""
        if symbol in self.positions:
            self.positions[symbol]['status'] = 'CLOSED'
            self.positions[symbol]['closed_at'] = datetime.now().isoformat()
            self.save()
            logger.info(f"🔒 Posição fechada: {symbol}")
    
    def remove_position(self, symbol: str):
        """Remove posição completamente"""
        if symbol in self.positions:
            del self.positions[symbol]
            self.save()
            logger.info(f"🗑️ Posição removida: {symbol}")
    
    def get_all_open(self) -> Dict:
        """Retorna todas posições abertas"""
        return {k: v for k, v in self.positions.items() if v.get('status') == 'OPEN'}
    
    def clear_all(self):
        """Limpa todas as posições (usar com cuidado!)"""
        self.positions = {}
        self.save()
        logger.warning("🗑️ Todas as posições foram limpas!")
