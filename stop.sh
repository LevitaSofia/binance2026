#!/bin/bash
# ========================================
# SANDRA QUANTUM PRO V2 - PARAR SERVIDOR
# ========================================

# Cores para output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

clear
echo ""
echo "========================================"
echo "  SANDRA QUANTUM PRO V2"
echo "  Parando servidor..."
echo "========================================"
echo ""

# Ir para diretório do script
cd "$(dirname "$0")"

# Método 1: Usar arquivo PID (se foi iniciado com start.sh em background)
if [ -f ".server.pid" ]; then
    PID=$(cat .server.pid)
    echo -e "${BLUE}[*]${NC} PID encontrado no arquivo: $PID"
    
    if ps -p $PID > /dev/null 2>&1; then
        echo -e "${BLUE}[*]${NC} Parando servidor (PID: $PID)..."
        kill $PID
        sleep 2
        
        # Verificar se parou
        if ps -p $PID > /dev/null 2>&1; then
            echo -e "${YELLOW}[!]${NC} Processo ainda rodando, forçando..."
            kill -9 $PID
        fi
        
        echo -e "${GREEN}[✓]${NC} Servidor parado com sucesso!"
        rm -f .server.pid
        exit 0
    else
        echo -e "${YELLOW}[!]${NC} Processo não encontrado (já parado?)"
        rm -f .server.pid
    fi
fi

# Método 2: Procurar processo Python rodando server.py
echo -e "${BLUE}[*]${NC} Procurando processos server.py..."
PIDS=$(pgrep -f "python.*server.py")

if [ -z "$PIDS" ]; then
    echo -e "${YELLOW}[!]${NC} Nenhum processo server.py encontrado"
    
    # Verificar se há algum Python na porta 5000
    if lsof -Pi :5000 -sTCP:LISTEN -t >/dev/null 2>&1 ; then
        PORT_PID=$(lsof -ti:5000)
        echo -e "${YELLOW}[!]${NC} Mas há um processo na porta 5000 (PID: $PORT_PID)"
        read -p "Deseja matar este processo? (s/N): " response
        if [[ "$response" =~ ^[Ss]$ ]]; then
            kill -9 $PORT_PID
            echo -e "${GREEN}[✓]${NC} Processo na porta 5000 finalizado"
        fi
    else
        echo -e "${GREEN}[✓]${NC} Servidor não está rodando"
    fi
else
    echo -e "${BLUE}[*]${NC} Processos encontrados:"
    echo "$PIDS" | while read pid; do
        echo -e "  ${YELLOW}→${NC} PID: $pid - $(ps -p $pid -o comm=)"
    done
    
    echo ""
    read -p "Deseja parar TODOS esses processos? (S/n): " response
    
    if [[ ! "$response" =~ ^[Nn]$ ]]; then
        echo -e "${BLUE}[*]${NC} Parando processos..."
        echo "$PIDS" | while read pid; do
            kill $pid 2>/dev/null
        done
        
        sleep 2
        
        # Verificar se ainda estão rodando
        REMAINING=$(pgrep -f "python.*server.py")
        if [ ! -z "$REMAINING" ]; then
            echo -e "${YELLOW}[!]${NC} Alguns processos ainda rodando, forçando..."
            pkill -9 -f "python.*server.py"
        fi
        
        echo -e "${GREEN}[✓]${NC} Servidor(es) parado(s) com sucesso!"
    else
        echo -e "${RED}[!]${NC} Operação cancelada"
        exit 1
    fi
fi

# Limpar arquivos temporários
rm -f .server.pid nohup.out

# Verificação final
echo ""
echo -e "${BLUE}[*]${NC} Verificação final..."
if pgrep -f "python.*server.py" > /dev/null; then
    echo -e "${RED}[!]${NC} AVISO: Ainda há processos rodando!"
    echo -e "${RED}[!]${NC} PIDs: $(pgrep -f 'python.*server.py' | tr '\n' ' ')"
else
    echo -e "${GREEN}[✓]${NC} Nenhum processo server.py rodando"
fi

if lsof -Pi :5000 -sTCP:LISTEN -t >/dev/null 2>&1 ; then
    echo -e "${YELLOW}[!]${NC} Porta 5000 ainda em uso (PID: $(lsof -ti:5000))"
else
    echo -e "${GREEN}[✓]${NC} Porta 5000 livre"
fi

echo ""
echo "========================================"
echo "  OPERAÇÃO CONCLUÍDA"
echo "========================================"
echo ""
