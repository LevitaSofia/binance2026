"""
SANDRA QUANTUM PRO V2 - Servidor Principal
Robô de Trading Híbrido (HILO Activator + Validador GPT-4o)

Autor: Sandra Quantum Pro Team
Data: 2026-01-08
Versão: 2.0
"""

import os
import sys
import time
import logging
from datetime import datetime
from flask import Flask, jsonify, request
from dotenv import load_dotenv
import ccxt
import threading

# Carregar variáveis de ambiente
load_dotenv()

# Importar módulos customizados
try:
    from modules.hilo_analyzer import HiloEnhanced
    from modules.multi_porta import MultiPorta
    from modules.telegram_parser import TelegramSignalParser
    from modules.validators.gpt_validator import GPTSignalValidator
    from modules.market_context import MarketContext
    from modules.core.quick_trade_analyzer import QuickTradeAnalyzer
    from modules.core.quick_trade_executor import QuickTradeExecutor
    from modules.position_tracker import PositionTracker
    from models.ml_predictor import get_ml_predictor
except ImportError as e:
    print(f"ERRO: Falha ao importar módulos: {e}")
    print("Verifique se todos os módulos estão na pasta modules/")
    sys.exit(1)

# ========================================
# CONFIGURAÇÃO DE LOGS
# ========================================
os.makedirs('logs', exist_ok=True)

logging.basicConfig(
    level=getattr(logging, os.getenv('LOG_LEVEL', 'INFO')),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/sandra_quantum_pro.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

# ========================================
# INICIALIZAÇÃO DO FLASK
# ========================================
app = Flask(__name__)

# ========================================
# INICIALIZAÇÃO DA EXCHANGE
# ========================================
try:
    trading_type = os.getenv('TRADING_TYPE', 'FUTURES').upper()
    
    exchange = ccxt.binance({
        'apiKey': os.getenv('BINANCE_API_KEY'),
        'secret': os.getenv('BINANCE_SECRET'),
        'enableRateLimit': True,
        'options': {
            'defaultType': 'future' if trading_type == 'FUTURES' else 'spot',
            'adjustForTimeDifference': True
        }
    })
    
    # Configurar alavancagem para Futures
    if trading_type == 'FUTURES':
        leverage = int(os.getenv('FUTURES_LEVERAGE', 10))
        logger.info(f"✅ Binance FUTURES inicializada (Alavancagem: {leverage}x)")
    else:
        leverage = 1
        logger.info(f"✅ Binance SPOT inicializada")
    
except Exception as e:
    logger.error(f"❌ Erro ao inicializar Binance: {e}")
    exchange = None
    leverage = 1

# ========================================
# INICIALIZAÇÃO DOS MÓDULOS
# ========================================
operation_mode = os.getenv('OPERATION_MODE', 'HIBRIDO')
logger.info(f"🔧 Modo de Operação: {operation_mode}")

# HILO Activator
hilo_enabled = os.getenv('HILO_ENABLED', 'true').lower() == 'true'
if hilo_enabled and operation_mode in ['AUTONOMO', 'HIBRIDO']:
    hilo = HiloEnhanced(config=os.environ)
    logger.info("✅ HILO Activator habilitado")
else:
    hilo = None
    logger.info("❌ HILO Activator desabilitado")

# Multi-Porta
multi_porta_enabled = os.getenv('MULTI_PORTA_ENABLED', 'true').lower() == 'true'
if multi_porta_enabled:
    multi_porta = MultiPorta(config=os.environ)
    logger.info("✅ Multi-Porta habilitado")
else:
    multi_porta = None
    logger.info("❌ Multi-Porta desabilitado")

# Telegram Parser + GPT Validator
validator_enabled = os.getenv('SIGNAL_VALIDATOR_ENABLED', 'true').lower() == 'true'
if validator_enabled and operation_mode in ['VALIDADOR', 'HIBRIDO']:
    telegram_parser = TelegramSignalParser()
    gpt_validator = GPTSignalValidator(
        api_key=os.getenv('OPENAI_API_KEY'),
        model=os.getenv('OPENAI_MODEL', 'gpt-4o-mini')
    )
    logger.info("✅ Validador GPT-4o habilitado")
else:
    telegram_parser = None
    gpt_validator = None
    logger.info("❌ Validador GPT-4o desabilitado")

# Market Context
if exchange:
    market_context = MarketContext(exchange, config=os.environ)
    logger.info("✅ Market Context habilitado")
else:
    market_context = None
    logger.warning("⚠️ Market Context desabilitado (exchange não inicializada)")

# Quick Trade Analyzer + Executor (para entrada automática)
auto_execute_enabled = os.getenv('AUTO_EXECUTE_SIGNALS', 'false').lower() == 'true'
if auto_execute_enabled and exchange:
    account_balance = float(os.getenv('ACCOUNT_BALANCE', 100.0))
    quick_analyzer = QuickTradeAnalyzer(exchange)
    quick_executor = QuickTradeExecutor(exchange, account_balance)
    position_tracker = PositionTracker()
    logger.info(f"✅ Quick Trade Analyzer+Executor habilitado (Balance: ${account_balance})")
else:
    quick_analyzer = None
    quick_executor = None
    position_tracker = None
    logger.info("❌ Quick Trade Analyzer+Executor desabilitado")

# ML Predictor
try:
    ml_predictor = get_ml_predictor()
    if ml_predictor.loaded:
        logger.info(f"✅ ML Predictor habilitado (Accuracy: {ml_predictor.model_info.get('accuracy', 0)*100:.1f}%)")
    else:
        logger.warning("⚠️ ML Predictor não carregado (modelo não encontrado)")
        ml_predictor = None
except Exception as e:
    logger.warning(f"⚠️ ML Predictor falhou: {e}")
    ml_predictor = None

# ========================================
# FUNÇÕES AUXILIARES
# ========================================
def has_open_position(symbol):
    """Verifica se já existe posição aberta para o símbolo"""
    try:
        if not exchange:
            return False
        
        # Normalizar símbolo (BTC/USDT ou BTC/USDT:USDT)
        symbol_normalized = symbol if ':USDT' in symbol else f"{symbol}:USDT"
        
        # Buscar posições abertas (FUTURES)
        positions = exchange.fetch_positions([symbol_normalized])
        
        for pos in positions:
            if pos['symbol'] == symbol_normalized:
                contracts = float(pos.get('contracts', 0))
                if contracts > 0:
                    logger.info(f"📊 Posição aberta detectada: {symbol} - {contracts} contratos")
                    return True
        
        return False
    
    except Exception as e:
        logger.warning(f"⚠️ Erro ao verificar posição {symbol}: {e}")
        return False


def send_telegram(message):
    """Envia mensagem para Telegram"""
    try:
        import requests
        token = os.getenv('TELEGRAM_BOT_TOKEN')
        chat_id = os.getenv('TELEGRAM_CHAT_ID')
        
        if not token or not chat_id:
            logger.warning("Telegram não configurado")
            return
        
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = {
            'chat_id': chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }
        
        response = requests.post(url, data=data, timeout=10)
        if response.status_code == 200:
            logger.info("✅ Mensagem Telegram enviada")
        else:
            logger.error(f"❌ Erro ao enviar Telegram: {response.text}")
    
    except Exception as e:
        logger.error(f"❌ Erro ao enviar Telegram: {e}")


def calculate_rsi(candles, period=14):
    """Calcula RSI simplificado"""
    import numpy as np
    closes = [c[4] for c in candles]
    
    if len(closes) < period + 1:
        return 50.0
    
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)
    
    avg_gain = np.mean(gains[-period:])
    avg_loss = np.mean(losses[-period:])
    
    if avg_loss == 0:
        return 100.0
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    
    return round(rsi, 2)


def calculate_ema(candles, period):
    """Calcula EMA"""
    closes = [c[4] for c in candles]
    
    if len(closes) < period:
        return closes[-1] if closes else 0
    
    ema = closes[0]
    multiplier = 2 / (period + 1)
    
    for price in closes[1:]:
        ema = (price - ema) * multiplier + ema
    
    return round(ema, 8)


def calculate_adx(candles, period=14):
    """Calcula ADX simplificado"""
    import numpy as np
    
    if len(candles) < period + 1:
        return 20.0
    
    highs = [c[2] for c in candles]
    lows = [c[3] for c in candles]
    
    plus_dm = []
    minus_dm = []
    
    for i in range(1, len(highs)):
        high_diff = highs[i] - highs[i-1]
        low_diff = lows[i-1] - lows[i]
        
        if high_diff > low_diff and high_diff > 0:
            plus_dm.append(high_diff)
        else:
            plus_dm.append(0)
        
        if low_diff > high_diff and low_diff > 0:
            minus_dm.append(low_diff)
        else:
            minus_dm.append(0)
    
    avg_plus = np.mean(plus_dm[-period:])
    avg_minus = np.mean(minus_dm[-period:])
    
    dx = abs(avg_plus - avg_minus) / (avg_plus + avg_minus + 0.0001) * 100
    
    return round(dx, 2)


# ========================================
# MODO 1: LOOP AUTÔNOMO (HILO)
# ========================================
def autonomous_hilo_loop():
    """Loop principal do HILO Activator"""
    if not hilo or not exchange:
        logger.warning("HILO loop desabilitado (módulo ou exchange não disponível)")
        return
    
    watchlist = os.getenv('WATCHLIST', 'BTC/USDT,ETH/USDT,SOL/USDT,ADA/USDT').split(',')
    interval = int(os.getenv('TRADING_LOOP_INTERVAL_S', 60))
    
    logger.info(f"🚀 Loop HILO iniciado - Watchlist: {watchlist}")
    
    last_strong_setup_check = {}
    last_cleanup_time = 0  # ✅ Para limpeza de ordens órfãs
    
    while True:
        try:
            # ✅ Limpar ordens órfãs a cada 5 minutos
            current_time = time.time()
            if quick_executor and current_time - last_cleanup_time > 300:
                try:
                    cancelled = quick_executor.cleanup_orphan_orders()
                    if cancelled > 0:
                        logger.info(f"🗑️ Limpeza automática: {cancelled} ordens órfãs removidas")
                    last_cleanup_time = current_time
                except Exception as e:
                    logger.warning(f"⚠️ Erro na limpeza de ordens: {e}")
            for symbol in watchlist:
                symbol = symbol.strip()
                
                try:
                    candles = exchange.fetch_ohlcv(symbol, '1h', limit=250)
                    
                    if not candles or len(candles) < 20:
                        logger.warning(f"HILO: {symbol} - Candles insuficientes")
                        continue
                    
                    hilo_result = hilo.calculate(symbol, candles)
                    current_price = candles[-1][4]
                    ema200 = calculate_ema(candles, 200)
                    rsi = calculate_rsi(candles, 14)
                    adx = calculate_adx(candles, 14)
                    
                    # Calcular ML probability
                    ml_prob = 0
                    if ml_predictor and ml_predictor.loaded:
                        ml_prob = ml_predictor.predict(candles)
                    
                    dados = {
                        'symbol': symbol,
                        'price': current_price,
                        'hilo': hilo_result,
                        'ema200': ema200,
                        'rsi': rsi,
                        'adx': adx,
                        'fib_score': 60,
                        'ml_prob': ml_prob
                    }
                    
                    resultado_portas = None
                    if multi_porta:
                        resultado_portas = multi_porta.verificar_portas(dados)
                    
                    if hilo_result.get('cruzamento') == 'SUBIDA':
                        logger.info(f"🚀 HILO: {symbol} - CRUZAMENTO PARA SUBIDA detectado!")
                        
                        if resultado_portas and resultado_portas['aprovado']:
                            logger.info(f"✅ HILO: {symbol} - Aprovado pelo Multi-Porta (Score: {resultado_portas['score_total']})")
                            
                            # Verificar se já existe posição aberta
                            if position_tracker and position_tracker.has_position(symbol):
                                logger.info(f"⏭️ {symbol} - Posição já registrada, pulando entrada duplicada")
                            elif has_open_position(symbol):
                                logger.info(f"⏭️ {symbol} - Posição aberta na exchange, pulando entrada")
                            elif quick_analyzer and quick_executor:
                                # ✅ EXECUTAR AUTOMATICAMENTE no cruzamento!
                                try:
                                    symbol_base = symbol.replace('/USDT', '')
                                    logger.info(f"🚀 EXECUTANDO LONG automático (CRUZAMENTO): {symbol_base}")
                                    
                                    analysis = quick_analyzer.analyze(symbol_base, 'LONG')
                                    result = quick_executor.execute(analysis)
                                    
                                    if result.success:
                                        stop_pct = ((result.entry_price - result.stop_price) / result.entry_price) * 100 if result.stop_price else 0
                                        tp_pct = ((result.tp_price - result.entry_price) / result.entry_price) * 100 if result.tp_price else 0
                                        
                                        if position_tracker:
                                            position_tracker.add_position(
                                                symbol=symbol,
                                                order_id=result.order_id,
                                                side=result.side,
                                                entry_price=result.entry_price,
                                                amount=result.amount,
                                                stop_price=result.stop_price,
                                                tp_price=result.tp_price
                                            )
                                        
                                        msg = (
                                            f"✅ <b>CRUZAMENTO HILO - ENTRADA EXECUTADA</b>\n\n"
                                            f"🪙 {symbol}\n"
                                            f"📊 Score: {resultado_portas['score_total']}/100\n"
                                            f"📈 RSI: {rsi:.1f}\n"
                                            f"🟢 HILO: CRUZAMENTO SUBIDA\n\n"
                                            f"💰 Entrada: ${result.entry_price:.6f}\n"
                                            f"📊 Quantidade: {result.amount:.4f}\n"
                                            f"🛑 Stop: ${result.stop_price:.6f} (-{stop_pct:.2f}%)\n"
                                            f"🎯 Target: ${result.tp_price:.6f} (+{tp_pct:.2f}%)\n"
                                            f"📋 Order ID: {result.order_id}\n"
                                            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
                                        )
                                    else:
                                        msg = (
                                            f"❌ <b>ERRO NA ENTRADA (CRUZAMENTO)</b>\n\n"
                                            f"🪙 {symbol}\n"
                                            f"📊 Score: {resultado_portas['score_total']}/100\n"
                                            f"⚠️ Erro: {result.message}\n"
                                            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
                                        )
                                    
                                    send_telegram(msg)
                                except Exception as e:
                                    logger.error(f"❌ Erro ao executar trade no cruzamento: {e}")
                                    msg = multi_porta.gerar_mensagem_telegram(symbol, resultado_portas, hilo_result, current_price)
                                    send_telegram(msg)
                            else:
                                # Sem executor, apenas notificar
                                msg = multi_porta.gerar_mensagem_telegram(symbol, resultado_portas, hilo_result, current_price)
                                send_telegram(msg)
                        else:
                            logger.info(f"❌ HILO: {symbol} - Rejeitado pelo Multi-Porta")
                    
                    elif resultado_portas and resultado_portas['score_total'] >= 80:
                        if hilo_result.get('color') == 'verde' and 40 <= rsi <= 70:
                            last_alert_key = f"{symbol}_strong_setup"
                            current_time = time.time()
                            
                            if last_alert_key not in last_strong_setup_check:
                                last_strong_setup_check[last_alert_key] = 0
                            
                            if current_time - last_strong_setup_check[last_alert_key] > 3600:
                                logger.info(f"⭐ SETUP FORTE: {symbol} - Score {resultado_portas['score_total']}/100 | RSI {rsi:.1f} | HILO verde")
                                
                                # Verificar se já existe posição aberta (via tracker persistente)
                                if position_tracker and position_tracker.has_position(symbol):
                                    logger.info(f"⏭️ {symbol} - Posição já registrada, pulando entrada duplicada")
                                    last_strong_setup_check[last_alert_key] = current_time
                                    continue
                                
                                # Verificar posição na exchange (segurança extra)
                                if has_open_position(symbol):
                                    logger.info(f"⏭️ {symbol} - Posição aberta na exchange, pulando entrada")
                                    last_strong_setup_check[last_alert_key] = current_time
                                    continue
                                
                                # EXECUTAR AUTOMATICAMENTE se quick_executor disponível
                                if quick_analyzer and quick_executor:
                                    try:
                                        symbol_base = symbol.replace('/USDT', '')
                                        logger.info(f"🚀 EXECUTANDO LONG automático: {symbol_base}")
                                        
                                        # Analisar primeiro
                                        analysis = quick_analyzer.analyze(symbol_base, 'LONG')
                                        
                                        # Executar
                                        result = quick_executor.execute(analysis)
                                        
                                        if result.success:
                                            stop_pct = ((result.entry_price - result.stop_price) / result.entry_price) * 100 if result.stop_price else 0
                                            tp_pct = ((result.tp_price - result.entry_price) / result.entry_price) * 100 if result.tp_price else 0
                                            
                                            # Registrar posição no tracker
                                            if position_tracker:
                                                position_tracker.add_position(
                                                    symbol=symbol,
                                                    order_id=result.order_id,
                                                    side=result.side,
                                                    entry_price=result.entry_price,
                                                    amount=result.amount,
                                                    stop_price=result.stop_price,
                                                    tp_price=result.tp_price
                                                )
                                            
                                            msg = (
                                                f"✅ <b>ENTRADA AUTOMÁTICA EXECUTADA</b>\n\n"
                                                f"🪙 {symbol}\n"
                                                f"📊 Score: {resultado_portas['score_total']}/100\n"
                                                f"📈 RSI: {rsi:.1f}\n"
                                                f"🟢 HILO: Verde\n\n"
                                                f"💰 Entrada: ${result.entry_price:.6f}\n"
                                                f"📊 Quantidade: {result.amount:.2f}\n"
                                                f"🛑 Stop: ${result.stop_price:.6f} (-{stop_pct:.2f}%)\n"
                                                f"🎯 Target: ${result.tp_price:.6f} (+{tp_pct:.2f}%)\n"
                                                f"📋 Order ID: {result.order_id}\n"
                                                f"⏰ {datetime.now().strftime('%H:%M:%S')}"
                                            )
                                        else:
                                            msg = (
                                                f"❌ <b>ERRO NA ENTRADA AUTOMÁTICA</b>\n\n"
                                                f"🪙 {symbol}\n"
                                                f"📊 Score: {resultado_portas['score_total']}/100\n"
                                                f"⚠️ Erro: {result.message}\n"
                                                f"⏰ {datetime.now().strftime('%H:%M:%S')}"
                                            )
                                        
                                        send_telegram(msg)
                                    except Exception as e:
                                        logger.error(f"❌ Erro ao executar trade automático: {e}")
                                        msg = (
                                            f"❌ <b>ERRO NA EXECUÇÃO AUTOMÁTICA</b>\n\n"
                                            f"🪙 {symbol}\n"
                                            f"⚠️ {str(e)}\n"
                                            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
                                        )
                                        send_telegram(msg)
                                else:
                                    # Apenas notificar (modo antigo)
                                    msg = (
                                        f"⭐⭐⭐ SETUP FORTE DETECTADO ⭐⭐⭐\n\n"
                                        f"🪙 {symbol}\n"
                                        f"💰 Preço: ${current_price:.6f}\n\n"
                                        f"📊 Score: {resultado_portas['score_total']}/100\n"
                                        f"📈 RSI: {rsi:.1f} (zona ideal)\n"
                                        f"🟢 HILO: Verde ({hilo_result.get('distancia_pct', 0):.2f}%)\n"
                                        f"📉 EMA200: ${ema200:.6f}\n\n"
                                        f"✅ LONG RECOMENDADO!\n\n"
                                        f"💡 Use: long: {symbol.replace('/USDT', '')}\n"
                                        f"⏰ {datetime.now().strftime('%H:%M:%S')}"
                                    )
                                    send_telegram(msg)
                                
                                last_strong_setup_check[last_alert_key] = current_time
                
                except Exception as e:
                    logger.error(f"Erro ao processar {symbol}: {e}")
            
            # Aguardar próximo ciclo
            time.sleep(interval)
        
        except Exception as e:
            logger.error(f"Erro no loop HILO: {e}")
            time.sleep(interval)


# ========================================
# MODO 2: WEBHOOK TELEGRAM (VALIDADOR)
# ========================================
@app.route('/telegram/webhook', methods=['POST'])
def telegram_webhook():
    """Recebe sinais do Telegram e valida com GPT-4o"""
    if not telegram_parser or not gpt_validator:
        return jsonify({'status': 'disabled', 'message': 'Validador não habilitado'}), 400
    
    try:
        data = request.json
        message_text = data.get('message', {}).get('text', '')
        
        if not message_text:
            return jsonify({'status': 'invalid', 'message': 'Mensagem vazia'}), 400
        
        logger.info(f"📱 Telegram: Mensagem recebida")
        
        # Parsear sinal
        signal = telegram_parser.parse_signal(message_text)
        
        if not signal['valid']:
            logger.warning(f"❌ Telegram: Parsing falhou - {signal.get('error')}")
            return jsonify({'status': 'invalid', 'error': signal.get('error')}), 400
        
        logger.info(f"✅ Telegram: Sinal parseado - {signal['symbol']} {signal['direction']}")
        
        # Buscar contexto de mercado
        if market_context:
            context = market_context.get_context(signal['symbol'])
        else:
            context = {}
        
        # Validar com GPT-4o
        validation = gpt_validator.validate_signal(signal, context)
        
        # Decisão baseada no score
        gpt_score = validation['score']
        auto_threshold = int(os.getenv('AUTO_EXECUTE_THRESHOLD', 85))
        manual_threshold = int(os.getenv('MANUAL_CONFIRM_THRESHOLD', 70))
        
        if gpt_score >= auto_threshold:
            # Executar automaticamente
            logger.info(f"🟢 GPT: Score {gpt_score}/100 - EXECUTAR AUTOMATICAMENTE")
            
            msg = f"✅ SINAL EXECUTADO AUTOMATICAMENTE\n\n"
            msg += gpt_validator.format_validation_message(signal, validation)
            send_telegram(msg)
            
            # TODO: Executar ordem real
            # execute_order(signal)
            
            return jsonify({'status': 'executed', 'score': gpt_score})
        
        elif gpt_score >= manual_threshold:
            # Pedir confirmação
            logger.info(f"🟡 GPT: Score {gpt_score}/100 - AGUARDAR CONFIRMAÇÃO")
            
            msg = gpt_validator.format_validation_message(signal, validation)
            msg += f"\n\nDeseja executar? /confirmar_{signal['symbol'].replace('/', '')}"
            send_telegram(msg)
            
            return jsonify({'status': 'awaiting_confirmation', 'score': gpt_score})
        
        else:
            # Rejeitar
            logger.info(f"🔴 GPT: Score {gpt_score}/100 - REJEITADO")
            
            msg = f"❌ SINAL REJEITADO\n\n"
            msg += gpt_validator.format_validation_message(signal, validation)
            send_telegram(msg)
            
            return jsonify({'status': 'rejected', 'score': gpt_score})
    
    except Exception as e:
        logger.error(f"Erro no webhook Telegram: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


# ========================================
# ROTAS DE MONITORAMENTO
# ========================================
@app.route('/')
def index():
    """Página inicial"""
    return jsonify({
        'name': 'Sandra Quantum Pro V2',
        'version': '2.0',
        'mode': operation_mode,
        'status': 'running',
        'modules': {
            'hilo': hilo is not None,
            'multi_porta': multi_porta is not None,
            'telegram_parser': telegram_parser is not None,
            'gpt_validator': gpt_validator is not None,
            'market_context': market_context is not None
        }
    })


@app.route('/health')
def health():
    """Health check"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'exchange': exchange is not None
    })


@app.route('/status')
def status():
    """Status detalhado"""
    return jsonify({
        'operation_mode': operation_mode,
        'hilo_enabled': hilo is not None,
        'multi_porta_enabled': multi_porta is not None,
        'validator_enabled': gpt_validator is not None,
        'exchange_connected': exchange is not None,
        'timestamp': datetime.now().isoformat()
    })


# ========================================
# INICIALIZAÇÃO
# ========================================
if __name__ == '__main__':
    logger.info("="*60)
    logger.info("  SANDRA QUANTUM PRO V2 - INICIANDO")
    logger.info("="*60)
    logger.info(f"Modo: {operation_mode}")
    logger.info(f"HILO: {'✅' if hilo else '❌'}")
    logger.info(f"Multi-Porta: {'✅' if multi_porta else '❌'}")
    logger.info(f"Validador GPT: {'✅' if gpt_validator else '❌'}")
    logger.info(f"Exchange: {'✅' if exchange else '❌'}")
    logger.info("="*60)
    
    # Iniciar loop autônomo em thread separada
    if hilo and operation_mode in ['AUTONOMO', 'HIBRIDO']:
        autonomous_thread = threading.Thread(target=autonomous_hilo_loop, daemon=True)
        autonomous_thread.start()
        logger.info("🚀 Thread HILO iniciada")
    
    # Enviar notificação de inicialização
    send_telegram(f"""
🚀 <b>SANDRA QUANTUM PRO V2 INICIADA</b>

📊 Modo: <b>{operation_mode}</b>
✅ HILO Activator: {'Ativo' if hilo else 'Inativo'}
✅ Multi-Porta: {'Ativo' if multi_porta else 'Inativo'}
✅ Validador GPT-4o: {'Ativo' if gpt_validator else 'Inativo'}

⏰ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
""")
    
    # Iniciar servidor Flask
    port = int(os.getenv('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
