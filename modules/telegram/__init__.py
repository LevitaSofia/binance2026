"""
Módulo de processamento de sinais do Telegram
"""

from .signal_parser import TelegramSignalParser, SignalData, SignalType, StopType, Target
from .signal_validator import SignalValidator, ValidationResult, ValidationDecision
from .signal_executor import SignalExecutor, ExecutionResult
from .signal_monitor import SignalMonitor, PositionStatus

__all__ = [
    'TelegramSignalParser',
    'SignalData',
    'SignalType',
    'StopType',
    'Target',
    'SignalValidator',
    'ValidationResult',
    'ValidationDecision',
    'SignalExecutor',
    'ExecutionResult',
    'SignalMonitor',
    'PositionStatus'
]
