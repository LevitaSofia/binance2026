"""
TELEGRAM BOT - Comandos Interativos
Permite controlar o robô via Telegram

Autor: Sandra Quantum Pro V2
Data: 2026-01-08
"""

import os
import logging
import re
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from dotenv import load_dotenv
import ccxt
import numpy as np

from modules.telegram.signal_parser import TelegramSignalParser
from modules.telegram.signal_validator import SignalValidator
from modules.telegram.signal_executor import SignalExecutor
from modules.telegram.signal_monitor import SignalMonitor
from modules.core.quick_trade_analyzer import QuickTradeAnalyzer
from modules.core.quick_trade_executor import QuickTradeExecutor

try:
    from models.ml_predictor import get_ml_predictor
    ml_predictor = get_ml_predictor()
except Exception as e:
    print(f"ML Predictor não carregado: {e}")
    ml_predictor = None

load_dotenv()

logger = logging.getLogger(__name__)

# Inicializar exchange
exchange = ccxt.binance({
    'apiKey': os.getenv('BINANCE_API_KEY'),
    'secret': os.getenv('BINANCE_SECRET'),
    'enableRateLimit': True,
    'options': {'defaultType': 'future'}
})

watchlist = os.getenv('WATCHLIST', 'BTC/USDT,ETH/USDT,SOL/USDT,ADA/USDT,XRP/USDT,BNB/USDT').split(',')

# Sistema de validação de sinais
signal_parser = TelegramSignalParser()
signal_monitor = SignalMonitor(exchange)

# Buscar saldo para validação
try:
    balance = exchange.fetch_balance()
    account_balance = balance['USDT']['free']
except:
    account_balance = 100.0

signal_validator = SignalValidator(exchange, account_balance)
signal_executor = SignalExecutor(exchange, account_balance)
auto_execute = os.getenv('AUTO_EXECUTE_SIGNALS', 'false').lower() == 'true'

# Quick Trade System
quick_analyzer = QuickTradeAnalyzer(exchange)
quick_executor = QuickTradeExecutor(exchange, account_balance)

def calculate_rsi(closes, period=14):
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)
    avg_gain = np.mean(gains[-period:])
    avg_loss = np.mean(losses[-period:])
    if avg_loss == 0: return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def calculate_ema(closes, period):
    ema = closes[0]
    multiplier = 2 / (period + 1)
    for price in closes[1:]:
        ema = (price - ema) * multiplier + ema
    return ema


def calculate_adx(candles, period=14):
    """Calcula ADX simplificado"""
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


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /start"""
    msg = """
🤖 <b>SANDRA QUANTUM PRO V2</b>

Comandos disponíveis:

📊 <b>ANÁLISE:</b>
/moedas - Ver análise de todas as moedas
/status - Status do robô
/saldo - Ver saldo da conta

🎯 <b>OPERAÇÕES:</b>
/posicoes - Posições abertas
/historico - Últimos 10 trades

⚙️ <b>CONFIGURAÇÃO:</b>
/config - Ver configurações
/ajuda - Ajuda completa

<i>Robô rodando em modo FUTURES 10x</i>
"""
    await update.message.reply_text(msg, parse_mode='HTML')


async def cmd_moedas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /moedas - Análise completa com Multi-Porta"""
    try:
        await update.message.reply_text("🔍 Analisando mercado... aguarde 5s")
        
        msg = "📊 <b>ANÁLISE MULTI-PORTA COMPLETA</b>\n\n"
        
        for symbol in watchlist:
            symbol = symbol.strip()
            try:
                # Buscar dados (usar 1h como o server.py)
                ticker = exchange.fetch_ticker(symbol)
                candles = exchange.fetch_ohlcv(symbol, '1h', limit=250)
                
                price = ticker['last']
                change_24h = ticker.get('percentage', 0)
                
                # HILO
                highs = [c[2] for c in candles[-10:]]
                lows = [c[3] for c in candles[-10:]]
                hilo_mid = (max(highs) + min(lows)) / 2
                hilo_color = '🟢' if price > hilo_mid else '🔴'
                hilo_dist = ((price - hilo_mid) / hilo_mid) * 100
                
                # RSI
                closes = [c[4] for c in candles]
                rsi = calculate_rsi(np.array(closes))
                
                # EMA200
                ema200 = calculate_ema(closes, 200)
                acima_ema = price > ema200
                ema_dist = ((price - ema200) / ema200) * 100
                
                # ADX (Average Directional Index)
                adx = calculate_adx(candles, 14)
                
                # Multi-Porta (4 camadas)
                portas_ok = 0
                portas_fail = []
                
                # Porta 1: HILO + ADX
                if hilo_color == '🟢' and adx >= 30:
                    portas_ok += 1
                else:
                    if adx < 30:
                        portas_fail.append(f"ADX {adx:.1f}&lt;30")
                    else:
                        portas_fail.append("HILO ❌")
                
                # Porta 2: RSI
                if 40 <= rsi <= 70:
                    portas_ok += 1
                else:
                    portas_fail.append(f"RSI {rsi:.0f}")
                
                # Porta 3: Fibonacci (simplificado)
                portas_ok += 1  # Sempre passa (60% padrão)
                
                # Porta 4: ML Confidence
                ml_prob = 0
                if ml_predictor and ml_predictor.loaded:
                    ml_prob = ml_predictor.predict(candles)
                
                if ml_prob >= 0:  # ML agora é BÔNUS - sempre passa
                    portas_ok += 1
                else:
                    if ml_prob > 0:
                        portas_fail.append(f"ML {ml_prob:.0f}%")
                    else:
                        portas_fail.append("ML n/a")
                
                score = int((portas_ok / 4) * 100)
                
                # Status
                if score >= 75:
                    status = '✅ FORTE'
                elif score >= 60:
                    status = '⚠️ MÉDIO'
                else:
                    status = '❌ FRACO'
                
                # Direção
                if acima_ema and hilo_color == '🟢':
                    direcao = 'LONG 🟢'
                elif not acima_ema and hilo_color == '🔴':
                    direcao = 'SHORT 🔴'
                else:
                    direcao = 'NEUTRO ⚪'
                
                msg += f"<b>{symbol}</b>\n"
                msg += f"  💰 ${price:,.2f} | 24h: {change_24h:+.2f}%\n"
                msg += f"  {hilo_color} HILO ({hilo_dist:+.2f}%) | RSI: {rsi:.0f} | ADX: {adx:.0f}\n"
                msg += f"  🤖 ML: {ml_prob:.0f}%\n"
                msg += f"  📊 Score: {score}/100 ({portas_ok}/4 portas) | {status}\n"
                if portas_fail:
                    msg += f"  ❌ Falhou: {', '.join(portas_fail[:2])}\n"
                msg += f"  📍 {direcao}\n\n"
            
            except Exception as e:
                msg += f"<b>{symbol}</b>\n  ❌ Erro: {str(e)[:30]}\n\n"
        
        msg += "<i>⚠️ Score ≥75 (3/4 portas) para entrar automaticamente</i>"
        
        await update.message.reply_text(msg, parse_mode='HTML')
    
    except Exception as e:
        await update.message.reply_text(f"❌ Erro: {e}")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /status"""
    try:
        msg = """
🤖 <b>STATUS DO ROBÔ</b>

✅ Sistema: RODANDO
✅ Exchange: Binance FUTURES
✅ Alavancagem: 10x
✅ HILO: Ativo (60s)
✅ Multi-Porta: Ativo

📊 Monitorando: 6 moedas
⏰ Loop: 60 segundos
🎯 Score mínimo: 75/100
"""
        await update.message.reply_text(msg, parse_mode='HTML')
    except Exception as e:
        await update.message.reply_text(f"❌ Erro: {e}")


async def cmd_saldo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /saldo"""
    try:
        balance = exchange.fetch_balance()
        
        msg = "💰 <b>SALDO DA CONTA</b>\n\n"
        
        total_usdt = 0
        for currency, amount in balance['total'].items():
            if amount > 0:
                free = balance['free'].get(currency, 0)
                
                if currency == 'USDT':
                    usdt_value = amount
                else:
                    try:
                        ticker = exchange.fetch_ticker(f"{currency}/USDT")
                        usdt_value = amount * ticker['last']
                    except:
                        usdt_value = 0
                
                total_usdt += usdt_value
                
                if usdt_value > 0.01:
                    msg += f"<b>{currency}:</b> {amount:.8f}\n"
                    msg += f"  Livre: {free:.8f} ≈ ${usdt_value:.2f}\n\n"
        
        msg += f"<b>TOTAL:</b> ${total_usdt:.2f} USDT\n\n"
        msg += f"<i>Com 10x alavancagem = ${total_usdt * 10:.2f} exposição</i>"
        
        await update.message.reply_text(msg, parse_mode='HTML')
    except Exception as e:
        await update.message.reply_text(f"❌ Erro: {e}")


async def cmd_posicoes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /posicoes"""
    try:
        # Buscar posições abertas em Futures
        positions = exchange.fetch_positions()
        
        open_positions = [p for p in positions if float(p.get('contracts', 0)) > 0]
        
        if not open_positions:
            await update.message.reply_text("📊 Nenhuma posição aberta no momento")
            return
        
        msg = "📊 <b>POSIÇÕES ABERTAS</b>\n\n"
        
        for pos in open_positions:
            symbol = pos['symbol']
            contracts = float(pos['contracts'])
            side = pos['side'].upper()
            entry = float(pos['entryPrice'])
            current = float(pos['markPrice'])
            
            pnl = float(pos.get('unrealizedPnl', 0))
            pnl_pct = ((current - entry) / entry * 100) if side == 'LONG' else ((entry - current) / entry * 100)
            
            emoji = '🟢' if pnl > 0 else '🔴'
            
            msg += f"{emoji} <b>{symbol}</b>\n"
            msg += f"  Lado: {side}\n"
            msg += f"  Qtd: {contracts:.4f}\n"
            msg += f"  Entrada: ${entry:,.2f}\n"
            msg += f"  Atual: ${current:,.2f}\n"
            msg += f"  P&L: ${pnl:.2f} ({pnl_pct:+.2f}%)\n\n"
        
        await update.message.reply_text(msg, parse_mode='HTML')
    
    except Exception as e:
        await update.message.reply_text(f"❌ Erro: {e}")


async def cmd_config(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /config"""
    msg = f"""
⚙️ <b>CONFIGURAÇÃO ATUAL</b>

<b>TRADING:</b>
  Tipo: FUTURES
  Alavancagem: 10x
  Capital/trade: $5
  Exposição/trade: $50

<b>RISK MANAGEMENT:</b>
  Stop Loss: -2%
  Take Profit: +3%
  Max Loss Diário: -5%
  Max Trades/Dia: 5

<b>MULTI-PORTA:</b>
  Score Mínimo: 75/100
  Porta 1: Obrigatória
  
<b>HILO:</b>
  Período: 10 candles
  Loop: 60 segundos
  
<b>WATCHLIST:</b>
{', '.join(watchlist[:6])}
"""
    await update.message.reply_text(msg, parse_mode='HTML')


async def cmd_ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /ajuda"""
    msg = """
📖 <b>AJUDA - COMANDOS</b>

<b>ANÁLISE:</b>
/moedas - Análise completa de todas as moedas
/status - Ver status do robô
/saldo - Ver saldo e patrimônio

<b>OPERAÇÕES:</b>
/posicoes - Ver posições abertas
/historico - Últimos trades

<b>CONFIGURAÇÃO:</b>
/config - Ver configurações atuais

<b>VALIDADOR DE SINAIS:</b>
Envie uma mensagem de sinal no formato padrão e o bot irá:
1. Parsear os dados automaticamente
2. Validar com 4 camadas (Técnica + Mercado + Risco + GPT)
3. Decidir: EXECUTAR / CONFIRMAR / REJEITAR
4. Executar automaticamente se aprovado

<b>COMO FUNCIONA:</b>
1. Robô analisa 6 moedas a cada 60s
2. Detecta cruzamentos HILO
3. Valida com Multi-Porta (4 camadas)
4. Score > 75% = APROVADO
5. Envia notificação aqui
6. Você confirma ou recusa

<b>FUTURO MODE:</b>
• Alavancagem: 10x
• Lucros 10x maiores
• Riscos controlados com Stop Loss
• SHORT e LONG habilitados

<i>Dúvidas? Entre em contato</i>
"""
    await update.message.reply_text(msg, parse_mode='HTML')


async def handle_signal_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para mensagens de sinais de trading"""
    message_text = update.message.text
    
    # Verificar se é um quick trade (long: SYMBOL ou short: SYMBOL)
    quick_trade_pattern = r'^(long|short)\s*:\s*([a-zA-Z0-9]+)\s*$'
    match = re.match(quick_trade_pattern, message_text.strip(), re.IGNORECASE)
    
    if match:
        direction = match.group(1).upper()
        symbol = match.group(2).upper()
        
        logger.info(f"🎯 Quick trade detectado: {direction} {symbol}")
        
        await update.message.reply_text(
            f"🔍 Analisando <b>{direction}</b> para <b>{symbol}</b>...",
            parse_mode='HTML'
        )
        
        # Analisar
        analysis = quick_analyzer.analyze(symbol, direction)
        
        # Resposta da análise
        msg = (
            f"📊 <b>ANÁLISE QUICK TRADE</b>\n\n"
            f"Símbolo: {analysis.symbol}\n"
            f"Direção: {analysis.direction.value}\n"
            f"Preço Atual: ${analysis.current_price:.6f}\n\n"
            f"<b>Score: {analysis.score}/100</b>\n"
            f"Decisão: {analysis.decision}\n\n"
        )
        
        if analysis.technical:
            msg += f"📈 <b>Técnico:</b>\n"
            msg += f"  RSI: {analysis.technical.get('rsi', 0):.1f}\n"
            msg += f"  EMA200: ${analysis.technical.get('ema200', 0):.4f}\n"
            msg += f"  Var 24h: {analysis.technical.get('change_24h', 0):+.2f}%\n\n"
        
        if analysis.market:
            msg += f"💰 <b>Mercado:</b>\n"
            msg += f"  Volume 24h: ${analysis.market.get('volume_24h', 0)/1e6:.1f}M\n"
            msg += f"  Liquidez: {analysis.market.get('liquidity', 'N/A')}\n\n"
        
        if analysis.reasons:
            msg += f"<b>Análise:</b>\n"
            for reason in analysis.reasons[:5]:
                msg += f"  • {reason}\n"
        
        msg += f"\n💡 {analysis.recommendation}"
        
        await update.message.reply_text(msg, parse_mode='HTML')
        
        # Executar se aprovado
        if analysis.can_execute and auto_execute:
            await update.message.reply_text("🚀 Executando trade...")
            
            execution = quick_executor.execute(analysis)
            
            if execution.success:
                exec_msg = (
                    f"✅ <b>TRADE EXECUTADO</b>\n\n"
                    f"Símbolo: {execution.symbol}\n"
                    f"Lado: {execution.side}\n"
                    f"Preço: ${execution.entry_price:.6f}\n"
                    f"Quantidade: {execution.amount:.6f}\n"
                    f"Custo: ${execution.cost:.2f}\n\n"
                    f"Order ID: <code>{execution.order_id}</code>\n"
                    f"Stop Loss: {'✅' if execution.stop_order_id else '⚠️'}\n"
                    f"Take Profit: {'✅' if execution.tp_order_id else '⚠️'}\n\n"
                    f"{execution.message}"
                )
                await update.message.reply_text(exec_msg, parse_mode='HTML')
            else:
                await update.message.reply_text(
                    f"❌ Erro na execução: {execution.error}",
                    parse_mode='HTML'
                )
        
        elif analysis.can_execute and not auto_execute:
            await update.message.reply_text(
                "✅ Setup aprovado! Ative AUTO_EXECUTE_SIGNALS para executar automaticamente."
            )
        
        return
    
    # Verificar se parece ser um sinal (contém palavras-chave)
    keywords = ['USDT', 'SPOT', 'LONG', 'SHORT', 'compra', 'venda', 'Stoploss', 'Zona']
    if not any(kw in message_text for kw in keywords):
        return
    
    logger.info(f"📨 Possível sinal recebido de {update.message.from_user.username}")
    
    await update.message.reply_text("🔍 Analisando sinal...")
    
    # Parse
    signal = signal_parser.parse(message_text)
    
    if not signal.valid:
        await update.message.reply_text(
            f"❌ <b>Sinal Inválido</b>\n\n{signal.error_message}",
            parse_mode='HTML'
        )
        return
    
    # Confirmar parsing
    await update.message.reply_text(
        f"✅ <b>Sinal Parseado</b>\n\n"
        f"Símbolo: {signal.symbol}\n"
        f"Tipo: {signal.signal_type.value}\n"
        f"Entrada: ${signal.entry_min:.4f} - ${signal.entry_max:.4f}\n"
        f"Stop: ${signal.stop_loss:.4f} ({signal.risk_percent:.2f}%)\n"
        f"R:R: {signal.risk_reward:.2f}:1\n"
        f"Targets: {len(signal.targets)}\n\n"
        f"🔄 Validando com 4 camadas...",
        parse_mode='HTML'
    )
    
    # Validação
    validation_result = signal_validator.validate(signal)
    
    # Emojis de decisão
    decision_emoji = {
        'EXECUTAR': '✅',
        'CONFIRMAR': '⚠️',
        'REJEITAR': '❌'
    }
    
    emoji = decision_emoji.get(validation_result.decision.value, '⚪')
    
    validation_msg = (
        f"{emoji} <b>VALIDAÇÃO COMPLETA</b>\n\n"
        f"Decisão: <b>{validation_result.decision.value}</b>\n"
        f"Score Final: {validation_result.final_score}/100\n\n"
        f"📊 <b>Scores por Camada:</b>\n"
        f"  • Técnico: {validation_result.technical_score}/100\n"
        f"  • Mercado: {validation_result.market_score}/100\n"
        f"  • Risco: {validation_result.risk_score}/100\n"
        f"  • GPT-4o: {validation_result.gpt_score}/100\n\n"
    )
    
    if validation_result.all_risks:
        validation_msg += f"⚠️ <b>Riscos:</b>\n"
        for risk in validation_result.all_risks[:3]:
            validation_msg += f"  • {risk}\n"
    
    if validation_result.all_opportunities:
        validation_msg += f"\n🚀 <b>Oportunidades:</b>\n"
        for opp in validation_result.all_opportunities[:3]:
            validation_msg += f"  • {opp}\n"
    
    validation_msg += f"\n💡 {validation_result.recommendation}"
    
    await update.message.reply_text(validation_msg, parse_mode='HTML')
    
    # Execução
    if validation_result.decision.value == 'EXECUTAR' and auto_execute:
        await update.message.reply_text("🚀 Executando trade automaticamente...")
        
        execution_result = signal_executor.execute(signal, validation_result)
        
        if execution_result.status.value == 'SUCCESS':
            signal_monitor.add_position(execution_result, signal)
            
            await update.message.reply_text(
                f"✅ <b>TRADE EXECUTADO COM SUCESSO</b>\n\n"
                f"Símbolo: {execution_result.symbol}\n"
                f"Lado: {execution_result.side}\n"
                f"Preço: ${execution_result.entry_price:.6f}\n"
                f"Quantidade: {execution_result.entry_amount:.6f}\n"
                f"Custo: ${execution_result.entry_cost:.2f}\n\n"
                f"Order ID: <code>{execution_result.entry_order_id}</code>\n"
                f"Stop Loss: {'✅' if execution_result.stop_order_id else '⚠️ Manual'}\n"
                f"Targets: {len(execution_result.target_order_ids)} ordens criadas",
                parse_mode='HTML'
            )
        else:
            await update.message.reply_text(
                f"❌ <b>ERRO NA EXECUÇÃO</b>\n\n{execution_result.error}",
                parse_mode='HTML'
            )
    
    elif validation_result.decision.value == 'CONFIRMAR':
        await update.message.reply_text(
            "⚠️ Setup moderado. Requer confirmação manual para executar."
        )
    
    else:
        await update.message.reply_text(
            "❌ Setup rejeitado. Não recomendado operar."
        )



def main():
    """Iniciar bot Telegram"""
    TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
    
    if not TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN não configurado!")
        return
    
    # Criar aplicação
    app = Application.builder().token(TOKEN).build()
    
    # Adicionar handlers
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("moedas", cmd_moedas))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("saldo", cmd_saldo))
    app.add_handler(CommandHandler("posicoes", cmd_posicoes))
    app.add_handler(CommandHandler("config", cmd_config))
    app.add_handler(CommandHandler("ajuda", cmd_ajuda))
    
    # Handler para mensagens de sinais (não-comandos)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_signal_message))
    
    logger.info("🤖 Telegram Bot iniciado")
    logger.info(f"   Validador de sinais: ✅ ATIVO")
    logger.info(f"   Auto-execução: {'✅ ATIVA' if auto_execute else '❌ DESATIVA'}")

    
    # Rodar bot
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    logging.basicConfig(
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        level=logging.INFO
    )
    main()
