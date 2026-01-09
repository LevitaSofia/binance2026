"""
ML MODEL TRAINER - Sistema Multi-Porta
Treina modelo de Machine Learning para previsão de direção de preços

Autor: Sandra Quantum Pro V2
Data: 2026-01-08
"""

import os
import sys
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import logging
import joblib

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Adicionar diretório pai ao path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
import ccxt

load_dotenv()

# ========================================
# CONFIGURAÇÕES
# ========================================
SYMBOLS = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'DOGE/USDT', 'BNB/USDT', 'XRP/USDT', 'NEAR/USDT']
TIMEFRAME = '1h'
LOOKBACK_DAYS = 180  # ✅ AUMENTADO: Mais dados para melhor treinamento
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'ml_model.joblib')
SCALER_PATH = os.path.join(os.path.dirname(__file__), 'ml_scaler.joblib')


def calculate_indicators(df):
    """Calcula indicadores técnicos para features do ML"""
    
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
    
    # EMA Positions (relative)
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
    
    # HILO Approximation (simplified)
    df['hilo_high'] = df['high'].rolling(window=13).max()
    df['hilo_low'] = df['low'].rolling(window=13).min()
    df['hilo_mid'] = (df['hilo_high'] + df['hilo_low']) / 2
    df['hilo_position'] = (df['close'] - df['hilo_mid']) / (df['hilo_high'] - df['hilo_low'] + 0.0001)
    
    return df


def create_target(df, forward_periods=4, threshold_pct=0.5):
    """
    Cria target para classificação
    1 = Preço subiu mais que threshold em forward_periods
    0 = Preço não subiu o suficiente
    """
    future_pct = (df['close'].shift(-forward_periods) - df['close']) / df['close'] * 100
    df['target'] = (future_pct > threshold_pct).astype(int)
    return df


def fetch_historical_data(exchange, symbol, days=90):
    """Busca dados históricos da Binance"""
    logger.info(f"📊 Buscando dados de {symbol} ({days} dias)...")
    
    try:
        # Calcular limite de candles (1h = 24 por dia)
        limit = min(1000, days * 24)
        
        candles = exchange.fetch_ohlcv(symbol, TIMEFRAME, limit=limit)
        
        df = pd.DataFrame(candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df['symbol'] = symbol
        
        logger.info(f"   ✅ {len(df)} candles obtidos")
        return df
    
    except Exception as e:
        logger.error(f"   ❌ Erro ao buscar {symbol}: {e}")
        return None


def prepare_features(df):
    """Prepara features para treinamento"""
    feature_columns = [
        'rsi', 'ema9_pct', 'ema21_pct', 'ema50_pct', 'ema200_pct',
        'macd', 'macd_signal', 'macd_hist',
        'bb_position', 'adx', 'atr_pct', 'volume_ratio',
        'pct_change_1h', 'pct_change_4h', 'pct_change_24h',
        'hilo_position'
    ]
    
    return df[feature_columns], feature_columns


def train_model():
    """Treina o modelo de ML"""
    logger.info("=" * 60)
    logger.info("  ML MODEL TRAINER - Sandra Quantum Pro V2")
    logger.info("=" * 60)
    
    # Inicializar exchange
    exchange = ccxt.binance({
        'apiKey': os.getenv('BINANCE_API_KEY'),
        'secret': os.getenv('BINANCE_SECRET'),
        'enableRateLimit': True,
        'options': {
            'defaultType': 'future',
            'adjustForTimeDifference': True
        }
    })
    
    # Coletar dados de todos os símbolos
    all_data = []
    
    for symbol in SYMBOLS:
        df = fetch_historical_data(exchange, symbol, LOOKBACK_DAYS)
        if df is not None and len(df) > 0:
            all_data.append(df)
    
    if not all_data:
        logger.error("❌ Nenhum dado coletado!")
        return False
    
    # Concatenar todos os dados
    combined_df = pd.concat(all_data, ignore_index=True)
    logger.info(f"\n📊 Total de candles: {len(combined_df)}")
    
    # Calcular indicadores
    logger.info("🔧 Calculando indicadores técnicos...")
    
    # Processar por símbolo para evitar contaminação entre ativos
    processed_dfs = []
    for symbol in SYMBOLS:
        symbol_df = combined_df[combined_df['symbol'] == symbol].copy()
        if len(symbol_df) > 0:
            symbol_df = symbol_df.sort_values('timestamp')
            symbol_df = calculate_indicators(symbol_df)
            symbol_df = create_target(symbol_df)
            processed_dfs.append(symbol_df)
    
    df = pd.concat(processed_dfs, ignore_index=True)
    
    # Remover NaN
    df = df.dropna()
    logger.info(f"📊 Amostras válidas após processamento: {len(df)}")
    
    if len(df) < 100:
        logger.error("❌ Dados insuficientes para treinamento!")
        return False
    
    # Preparar features
    X, feature_names = prepare_features(df)
    y = df['target']
    
    logger.info(f"📊 Features: {len(feature_names)}")
    logger.info(f"📊 Distribuição target: 1={y.sum()} ({y.mean()*100:.1f}%), 0={len(y)-y.sum()}")
    
    # Split treino/teste
    from sklearn.model_selection import train_test_split
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    # Normalizar features
    from sklearn.preprocessing import StandardScaler
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    # Treinar modelo
    logger.info("\n🤖 Treinando modelo Random Forest...")
    
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, classification_report, roc_auc_score
    
    model = RandomForestClassifier(
        n_estimators=100,
        max_depth=10,
        min_samples_split=10,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1
    )
    
    model.fit(X_train_scaled, y_train)
    
    # Avaliar modelo
    y_pred = model.predict(X_test_scaled)
    y_pred_proba = model.predict_proba(X_test_scaled)[:, 1]
    
    accuracy = accuracy_score(y_test, y_pred)
    auc = roc_auc_score(y_test, y_pred_proba)
    
    logger.info(f"\n📈 RESULTADOS:")
    logger.info(f"   Accuracy: {accuracy*100:.2f}%")
    logger.info(f"   AUC-ROC: {auc:.4f}")
    logger.info(f"\n{classification_report(y_test, y_pred)}")
    
    # Feature importance
    logger.info("\n📊 Feature Importance:")
    importance = pd.DataFrame({
        'feature': feature_names,
        'importance': model.feature_importances_
    }).sort_values('importance', ascending=False)
    
    for _, row in importance.head(10).iterrows():
        logger.info(f"   {row['feature']}: {row['importance']*100:.1f}%")
    
    # Salvar modelo e scaler
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    
    model_data = {
        'model': model,
        'feature_names': feature_names,
        'accuracy': accuracy,
        'auc': auc,
        'trained_at': datetime.now().isoformat(),
        'symbols': SYMBOLS,
        'samples': len(df)
    }
    
    joblib.dump(model_data, MODEL_PATH)
    joblib.dump(scaler, SCALER_PATH)
    
    logger.info(f"\n✅ Modelo salvo em: {MODEL_PATH}")
    logger.info(f"✅ Scaler salvo em: {SCALER_PATH}")
    
    return True


if __name__ == '__main__':
    success = train_model()
    if success:
        logger.info("\n🎉 Treinamento concluído com sucesso!")
    else:
        logger.error("\n❌ Treinamento falhou!")
        sys.exit(1)
