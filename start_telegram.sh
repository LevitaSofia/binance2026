#!/bin/bash
# Iniciar Telegram Bot (comandos interativos)

cd /home/ubuntu/bot2026binance

echo "🤖 Iniciando Telegram Bot..."

# Ativar ambiente virtual
source venv/bin/activate

# Instalar dependência do Telegram (se não estiver)
pip install python-telegram-bot -q

# Rodar bot em background
nohup python3 telegram_bot.py > logs/telegram_bot.log 2>&1 &
echo $! > .telegram_bot.pid

sleep 2

if ps -p $(cat .telegram_bot.pid) > /dev/null 2>&1; then
    echo "✅ Telegram Bot iniciado (PID: $(cat .telegram_bot.pid))"
    echo ""
    echo "Comandos disponíveis:"
    echo "  /moedas - Análise de mercado"
    echo "  /status - Status do robô"
    echo "  /saldo - Ver saldo"
    echo "  /posicoes - Posições abertas"
    echo "  /config - Configurações"
    echo ""
    echo "Ver logs: tail -f logs/telegram_bot.log"
else
    echo "❌ Falha ao iniciar Telegram Bot"
    cat logs/telegram_bot.log
fi
