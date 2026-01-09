"""
ML PREDICTOR - Sistema Multi-Porta
Carrega modelo treinado e faz previsões em tempo real

Autor: Sandra Quantum Pro V2
Data: 2026-01-08
"""

import os
import logging
import numpy as np
import pandas as pd
import joblib

logger = logging.getLogger(__name__)

# Paths do modelo
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'ml_model.joblib')
SCALER_PATH = os.path.join(os.path.dirname(__file__), 'ml_scaler.joblib')


class MLPredictor:
    """Carrega e usa modelo ML para previsões"""
    
    def __init__(self):
        self.model = None
        self.scaler = None
        self.feature_names = None
        self.loaded = False
        self.model_info = {}
        
        self._load_model()
    
    def _load_model(self):
        """Carrega modelo e scaler do disco"""
        try:
            if not os.path.exists(MODEL_PATH):
                logger.warning(f"⚠️ Modelo ML não encontrado: {MODEL_PATH}")
                return
            
            if not os.path.exists(SCALER_PATH):
                logger.warning(f"⚠️ Scaler ML não encontrado: {SCALER_PATH}")
                return
            
            # Carregar modelo
            model_data = joblib.load(MODEL_PATH)
            self.model = model_data['model']
            self.feature_names = model_data['feature_names']
            self.model_info = {
                'accuracy': model_data.get('accuracy', 0),
                'auc': model_data.get('auc', 0),
                'trained_at': model_data.get('trained_at', 'unknown'),
                'samples': model_data.get('samples', 0)
            }
            
            # Carregar scaler
            self.scaler = joblib.load(SCALER_PATH)
            
            self.loaded = True
            logger.info(f"✅ ML Model loaded - Accuracy: {self.model_info['accuracy']*100:.1f}%")
            
        except Exception as e:
            logger.error(f"❌ Erro ao carregar modelo ML: {e}")
            self.loaded = False
    
    def calculate_features(self, candles):
        """
        Calcula features a partir de candles OHLCV
        
        Args:
            candles: Lista de [timestamp, open, high, low, close, volume]
        
        Returns:
            dict com features calculadas
        """
        if len(candles) < 200:
            logger.warning(f"⚠️ Candles insuficientes para ML: {len(candles)}")
            return None
        
        df = pd.DataFrame(candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        
        # RSI
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss + 0.0001)
        df['rsi'] = 100 - (100 / (1 + rs))
        
        # EMAs
        df['ema9'] = df['close'].ewm(span=9, adjust=False).mean()
        df['ema21'] = df['close'].ewm(span=21, adjust=False).mean()
        df['ema50'] = df['close'].ewm(span=50, adjust=False).mean()
        df['ema200'] = df['close'].ewm(span=200, adjust=False).mean()
        
        # EMA Positions
        df['ema9_pct'] = (df['close'] - df['ema9']) / df['ema9'] * 100
        df['ema21_pct'] = (df['close'] - df['ema21']) / df['ema21'] * 100
        df['ema50_pct'] = (df['close'] - df['ema50']) / df['ema50'] * 100
        df['ema200_pct'] = (df['close'] - df['ema200']) / df['ema200'] * 100
        
        # MACD
        ema12 = df['close'].ewm(span=12, adjust=False).mean()
        ema26 = df['close'].ewm(span=26, adjust=False).mean()
        df['macd'] = ema12 - ema26
        df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()
        df['macd_hist'] = df['macd'] - df['macd_signal']
        
        # Bollinger Bands
        df['bb_middle'] = df['close'].rolling(window=20).mean()
        bb_std = df['close'].rolling(window=20).std()
        df['bb_upper'] = df['bb_middle'] + (bb_std * 2)
        df['bb_lower'] = df['bb_middle'] - (bb_std * 2)
        df['bb_position'] = (df['close'] - df['bb_lower']) / (df['bb_upper'] - df['bb_lower'] + 0.0001)
        
        # ADX
        high = df['high']
        low = df['low']
        close = df['close']
        
        plus_dm = high.diff()
        minus_dm = low.diff().abs()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        
        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        atr = tr.rolling(window=14).mean()
        plus_di = 100 * (plus_dm.rolling(window=14).mean() / (atr + 0.0001))
        minus_di = 100 * (minus_dm.rolling(window=14).mean() / (atr + 0.0001))
        
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di + 0.0001)
        df['adx'] = dx.rolling(window=14).mean()
        
        # ATR
        df['atr'] = atr
        df['atr_pct'] = df['atr'] / df['close'] * 100
        
        # Volume
        df['volume_sma'] = df['volume'].rolling(window=20).mean()
        df['volume_ratio'] = df['volume'] / (df['volume_sma'] + 0.0001)
        
        # Price changes
        df['pct_change_1h'] = df['close'].pct_change(1) * 100
        df['pct_change_4h'] = df['close'].pct_change(4) * 100
        df['pct_change_24h'] = df['close'].pct_change(24) * 100
        
        # HILO
        df['hilo_high'] = df['high'].rolling(window=13).max()
        df['hilo_low'] = df['low'].rolling(window=13).min()
        df['hilo_mid'] = (df['hilo_high'] + df['hilo_low']) / 2
        df['hilo_position'] = (df['close'] - df['hilo_mid']) / (df['hilo_high'] - df['hilo_low'] + 0.0001)
        
        # Pegar última linha (estado atual)
        last = df.iloc[-1]
        
        return {name: last[name] for name in self.feature_names if name in last}
    
    def predict(self, candles):
        """
        Faz previsão de probabilidade de subida
        
        Args:
            candles: Lista de candles OHLCV
        
        Returns:
            float: Probabilidade de subida (0-100%)
        """
        if not self.loaded:
            logger.debug("ML Model não carregado, retornando 0")
            return 0.0
        
        try:
            # Calcular features
            features = self.calculate_features(candles)
            
            if features is None:
                return 0.0
            
            # Criar array de features na ordem correta
            X = np.array([[features.get(name, 0) for name in self.feature_names]])
            
            # Verificar NaN/Inf
            if np.any(np.isnan(X)) or np.any(np.isinf(X)):
                logger.warning("⚠️ Features contêm NaN/Inf")
                X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
            
            # Normalizar
            X_scaled = self.scaler.transform(X)
            
            # Prever probabilidade
            proba = self.model.predict_proba(X_scaled)[0][1]
            
            return round(proba * 100, 2)
        
        except Exception as e:
            logger.error(f"❌ Erro na previsão ML: {e}")
            return 0.0
    
    def get_info(self):
        """Retorna informações do modelo"""
        return {
            'loaded': self.loaded,
            **self.model_info
        }


# Singleton global
_predictor = None

def get_ml_predictor():
    """Retorna instância singleton do MLPredictor"""
    global _predictor
    if _predictor is None:
        _predictor = MLPredictor()
    return _predictor
