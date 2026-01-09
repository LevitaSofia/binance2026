#!/bin/bash
# ========================================
# SANDRA QUANTUM PRO V2 - INICIAR SERVIDOR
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
echo "  Iniciando servidor..."
echo "========================================"
echo ""

# Ir para diretório do script
cd "$(dirname "$0")"
SCRIPT_DIR="$(pwd)"

echo -e "${BLUE}[*]${NC} Diretório: $SCRIPT_DIR"

# Verificar se já está rodando
if pgrep -f "python.*server.py" > /dev/null; then
    echo -e "${YELLOW}[!]${NC} AVISO: Servidor já está rodando!"
    echo -e "${YELLOW}[!]${NC} PID: $(pgrep -f 'python.*server.py')"
    echo ""
    read -p "Deseja parar o servidor antigo e iniciar novo? (s/N): " response
    if [[ "$response" =~ ^[Ss]$ ]]; then
        echo -e "${BLUE}[*]${NC} Parando servidor antigo..."
        pkill -f "python.*server.py"
        sleep 2
    else
        echo -e "${RED}[!]${NC} Operação cancelada"
        exit 1
    fi
fi

# Ativar ambiente virtual (se existir)
if [ -d "venv" ]; then
    echo -e "${BLUE}[*]${NC} Ativando ambiente virtual..."
    source venv/bin/activate
else
    echo -e "${YELLOW}[!]${NC} Ambiente virtual não encontrado"
    echo -e "${BLUE}[*]${NC} Usando Python global..."
fi

# Criar diretórios necessários
echo -e "${BLUE}[*]${NC} Criando diretórios de logs..."
mkdir -p logs
mkdir -p models

# Verificar se .env existe
if [ ! -f ".env" ]; then
    echo -e "${RED}[!]${NC} ERRO: Arquivo .env não encontrado!"
    echo -e "${RED}[!]${NC} Copie .env.example para .env e configure suas chaves"
    exit 1
fi

# Verificar dependências
echo -e "${BLUE}[*]${NC} Verificando dependências..."
python3 -c "import flask, ccxt, openai" 2>/dev/null
if [ $? -ne 0 ]; then
    echo -e "${YELLOW}[!]${NC} AVISO: Algumas dependências podem estar faltando"
    echo -e "${BLUE}[*]${NC} Instalando dependências..."
    pip3 install -r requirements.txt
fi

# Verificar porta 5000
if lsof -Pi :5000 -sTCP:LISTEN -t >/dev/null 2>&1 ; then
    echo -e "${YELLOW}[!]${NC} AVISO: Porta 5000 já está em uso!"
    echo -e "${YELLOW}[!]${NC} Processo: $(lsof -ti:5000)"
    read -p "Deseja matar o processo na porta 5000? (s/N): " response
    if [[ "$response" =~ ^[Ss]$ ]]; then
        kill -9 $(lsof -ti:5000)
        sleep 1
    fi
fi

# Exibir configurações
echo ""
echo "========================================"
echo "  CONFIGURAÇÕES DO SERVIDOR"
echo "========================================"
echo ""

# Ler algumas configs do .env
if [ -f ".env" ]; then
    MODE=$(grep "^OPERATION_MODE=" .env | cut -d'=' -f2)
    HILO_ENABLED=$(grep "^HILO_ENABLED=" .env | cut -d'=' -f2)
    VALIDATOR_ENABLED=$(grep "^SIGNAL_VALIDATOR_ENABLED=" .env | cut -d'=' -f2)
    
    echo -e "${GREEN}[✓]${NC} Modo Operação: ${YELLOW}${MODE:-HIBRIDO}${NC}"
    echo -e "${GREEN}[✓]${NC} HILO Activator: ${YELLOW}${HILO_ENABLED:-true}${NC}"
    echo -e "${GREEN}[✓]${NC} Validador GPT: ${YELLOW}${VALIDATOR_ENABLED:-true}${NC}"
fi

echo -e "${GREEN}[✓]${NC} Porta: ${YELLOW}5000${NC}"
echo -e "${GREEN}[✓]${NC} Logs: ${YELLOW}logs/sandra_quantum_pro.log${NC}"
echo ""
echo -e "${BLUE}[!]${NC} Pressione Ctrl+C para parar o servidor"
echo ""

# Opção de rodar em background
read -t 5 -p "Rodar em background? (s/N - 5s): " bg_response
echo ""

if [[ "$bg_response" =~ ^[Ss]$ ]]; then
    # Rodar em background
    echo -e "${BLUE}[*]${NC} Iniciando servidor em background..."
    nohup python3 server.py > logs/server.out 2>&1 &
    SERVER_PID=$!
    echo $SERVER_PID > .server.pid
    
    sleep 2
    
    if ps -p $SERVER_PID > /dev/null; then
        echo -e "${GREEN}[✓]${NC} Servidor iniciado com sucesso!"
        echo -e "${GREEN}[✓]${NC} PID: $SERVER_PID"
        echo -e "${BLUE}[*]${NC} Logs: tail -f logs/server.out"
        echo -e "${BLUE}[*]${NC} Parar: ./stop.sh ou kill $SERVER_PID"
    else
        echo -e "${RED}[!]${NC} Falha ao iniciar servidor"
        cat logs/server.out
        exit 1
    fi
else
    # Rodar em foreground
    echo "========================================"
    echo "  INICIANDO SERVIDOR FLASK"
    echo "========================================"
    echo ""
    
    python3 server.py
    
    # Se o servidor parar
    echo ""
    echo "========================================"
    echo "  SERVIDOR PARADO"
    echo "========================================"
    echo ""
fi
