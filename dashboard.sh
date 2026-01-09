#!/bin/bash
# Dashboard de monitoramento em tempo real
# Execute: ./dashboard.sh

python3 check_binance.py
echo ""
echo "╔══════════════════════════════════════════════════════════════════════╗"
echo "║  Ver dashboard completo:  cat analise_binance.txt                    ║"
echo "║  Ver logs em tempo real:  tail -f logs/server.out                    ║"
echo "║  Atualizar dashboard:     ./dashboard.sh                             ║"
echo "╚══════════════════════════════════════════════════════════════════════╝"
