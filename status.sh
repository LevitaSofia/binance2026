#!/bin/bash
# ========================================
# SANDRA QUANTUM PRO V2 - STATUS DO SERVIDOR
# ========================================

# Cores
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m'

clear
echo ""
echo "========================================"
echo "  SANDRA QUANTUM PRO V2 - STATUS"
echo "========================================"
echo ""

# Verificar processo server.py
echo -e "${BLUE}[*]${NC} Verificando processos..."
PIDS=$(pgrep -f "python.*server.py")

if [ -z "$PIDS" ]; then
    echo -e "${RED}[✗]${NC} Servidor NÃO está rodando"
    STATUS="PARADO"
else
    echo -e "${GREEN}[✓]${NC} Servidor RODANDO"
    echo -e "${YELLOW}  →${NC} PIDs: $PIDS"
    
    # Mostrar detalhes de cada processo
    echo "$PIDS" | while read pid; do
        UPTIME=$(ps -p $pid -o etime= | tr -d ' ')
        MEM=$(ps -p $pid -o %mem= | tr -d ' ')
        CPU=$(ps -p $pid -o %cpu= | tr -d ' ')
        echo -e "${YELLOW}  →${NC} PID $pid - Uptime: $UPTIME - CPU: ${CPU}% - MEM: ${MEM}%"
    done
    
    STATUS="RODANDO"
fi

# Verificar porta 5000
echo ""
echo -e "${BLUE}[*]${NC} Verificando porta 5000..."
if lsof -Pi :5000 -sTCP:LISTEN -t >/dev/null 2>&1 ; then
    PORT_PID=$(lsof -ti:5000)
    echo -e "${GREEN}[✓]${NC} Porta 5000 EM USO (PID: $PORT_PID)"
else
    echo -e "${RED}[✗]${NC} Porta 5000 LIVRE"
fi

# Verificar arquivo PID
echo ""
echo -e "${BLUE}[*]${NC} Verificando arquivo PID..."
if [ -f ".server.pid" ]; then
    SAVED_PID=$(cat .server.pid)
    echo -e "${YELLOW}[!]${NC} Arquivo .server.pid encontrado: $SAVED_PID"
    
    if ps -p $SAVED_PID > /dev/null 2>&1; then
        echo -e "${GREEN}[✓]${NC} Processo PID $SAVED_PID está ativo"
    else
        echo -e "${RED}[✗]${NC} Processo PID $SAVED_PID NÃO existe (arquivo desatualizado)"
    fi
else
    echo -e "${YELLOW}[!]${NC} Arquivo .server.pid não encontrado"
fi

# Verificar logs recentes
echo ""
echo -e "${BLUE}[*]${NC} Logs recentes (últimas 5 linhas)..."
if [ -f "logs/sandra_quantum_pro.log" ]; then
    echo -e "${YELLOW}════════════════════════════════════════${NC}"
    tail -n 5 logs/sandra_quantum_pro.log
    echo -e "${YELLOW}════════════════════════════════════════${NC}"
elif [ -f "logs/server.out" ]; then
    echo -e "${YELLOW}════════════════════════════════════════${NC}"
    tail -n 5 logs/server.out
    echo -e "${YELLOW}════════════════════════════════════════${NC}"
else
    echo -e "${RED}[✗]${NC} Nenhum log encontrado"
fi

# Estatísticas do sistema
echo ""
echo -e "${BLUE}[*]${NC} Estatísticas do sistema..."
echo -e "${YELLOW}  →${NC} Uptime: $(uptime -p)"
echo -e "${YELLOW}  →${NC} Load: $(uptime | awk -F'load average:' '{print $2}')"
echo -e "${YELLOW}  →${NC} Memória: $(free -h | awk 'NR==2 {print $3 "/" $2}')"

# Resumo final
echo ""
echo "========================================"
echo "  RESUMO"
echo "========================================"
echo -e "Status: ${GREEN}$STATUS${NC}"
echo ""

# Menu de ações
if [ "$STATUS" = "RODANDO" ]; then
    echo "Ações disponíveis:"
    echo "  1) Ver logs em tempo real"
    echo "  2) Parar servidor"
    echo "  3) Reiniciar servidor"
    echo "  0) Sair"
    echo ""
    read -p "Escolha uma opção: " option
    
    case $option in
        1)
            echo -e "${BLUE}[*]${NC} Mostrando logs (Ctrl+C para sair)..."
            sleep 1
            if [ -f "logs/sandra_quantum_pro.log" ]; then
                tail -f logs/sandra_quantum_pro.log
            else
                tail -f logs/server.out
            fi
            ;;
        2)
            ./stop.sh
            ;;
        3)
            ./stop.sh
            sleep 2
            ./start.sh
            ;;
        0)
            echo -e "${BLUE}[*]${NC} Saindo..."
            ;;
        *)
            echo -e "${RED}[!]${NC} Opção inválida"
            ;;
    esac
else
    echo "Servidor parado. Use ./start.sh para iniciar"
fi

echo ""
