from datetime import datetime
import json
import os
import queue
import re
import threading

import pandas as pd
import serial
import serial.tools.list_ports
import streamlit as st

HISTORICO_PATH = os.path.join(os.path.dirname(__file__), "historico_dashboard.json")

NOMES_MUSICAS = [
    "Africa",
    "Another Medium",
    "Axel F",
    "Bad Guy",
    "Bad Romance",
    "Beat It",
    "Careless Whisper",
    "Clair de Lune",
    "Clocks",
    "Crab Rave",
    "Dancing Queen",
    "Dj Got Us Falling In Love",
    "Do Re Mi Fa",
    "Dynamite",
    "Flight Of Bumblebee",
    "Fukashigi No Carte",
    "Golden",
    "Golden Wind",
    "Harry Potter",
    "Head Over Heels",
    "Hey Jude",
    "Homem Aranha 1900",
    "Hysteria",
    "Imperial March",
    "Interestelar",
    "Jump Up Super Star",
    "Korobeiniki (Tetris)",
    "L Theme",
    "Magnetic",
    "Mario Bros",
    "Minecraft (Sweden)",
    "Moonlight Sonata (3rd Mov)",
    "Morning Flower",
    "My Castle Town",
    "Never Gonna Give You Up",
    "New Donk City",
    "Numb",
    "Pink Panther",
    "Pirates",
    "Radio Ga Ga",
    "Sadness And Sorrow",
    "Shop Undertale",
    "Sonic",
    "Sweet Child O Mine",
    "Take On Me",
    "Thomas",
    "Thunderstruck",
    "Traitors Requiem",
    "Undertale (Megalovania)",
    "We Are Number One",
    "When Love Takes Over",
    "Wii Sports",
    "YMCA",
    "Zelda (Lost Woods)",
    "Musica Gravada pelo Usuario",
]

RANK_OPTIONS = ["Rank S", "Rank A", "Rank B", "Rank C", "Rank D"]
RANK_BADGE_COLORS = ["green", "blue", "yellow", "orange", "red"]


def calcular_estatisticas_musica(execucoes: list) -> dict:
    if not execucoes:
        return {
            "total_execucoes": 0,
            "media_score": 0.0,
            "melhor_score": 0,
            "pior_score": 0,
            "ultimo_score": 0,
            "tendencia": 0.0,
            "total_acertos": 0,
            "total_erros": 0,
            "taxa_acerto_media": 0.0,
            "melhor_classificacao": "-",
            "media_ritmo": None,
            "melhor_ritmo": None,
            "ultimo_ritmo": None,
            "tendencia_ritmo": 0.0,
        }

    scores = [int(item.get("score", 0)) for item in execucoes]
    ritmo_scores = [int(item["score_ritmo"]) for item in execucoes if item.get("score_ritmo") is not None]
    total_acertos = sum(int(item.get("acertos", 0)) for item in execucoes)
    total_erros = sum(int(item.get("erros", 0)) for item in execucoes)
    total_notas = total_acertos + total_erros
    media_score = round(sum(scores) / len(scores), 1)
    melhor_score = max(scores)
    pior_score = min(scores)
    ultimo_score = scores[0]
    if len(scores) > 1:
        media_anteriores = sum(scores[1:]) / len(scores[1:])
        tendencia = round(ultimo_score - media_anteriores, 1)
    else:
        tendencia = 0.0

    if ritmo_scores:
        media_ritmo = round(sum(ritmo_scores) / len(ritmo_scores), 1)
        melhor_ritmo = max(ritmo_scores)
        ultimo_ritmo = ritmo_scores[0]
        if len(ritmo_scores) > 1:
            media_ritmo_anteriores = sum(ritmo_scores[1:]) / len(ritmo_scores[1:])
            tendencia_ritmo = round(ultimo_ritmo - media_ritmo_anteriores, 1)
        else:
            tendencia_ritmo = 0.0
    else:
        media_ritmo = None
        melhor_ritmo = None
        ultimo_ritmo = None
        tendencia_ritmo = 0.0

    taxa_acerto = round((total_acertos / total_notas) * 100.0, 1) if total_notas > 0 else 0.0

    return {
        "total_execucoes": len(execucoes),
        "media_score": media_score,
        "melhor_score": melhor_score,
        "pior_score": pior_score,
        "ultimo_score": ultimo_score,
        "tendencia": tendencia,
        "total_acertos": total_acertos,
        "total_erros": total_erros,
        "taxa_acerto_media": taxa_acerto,
        "melhor_classificacao": classificar_desempenho(melhor_score),
        "media_ritmo": media_ritmo,
        "melhor_ritmo": melhor_ritmo,
        "ultimo_ritmo": ultimo_ritmo,
        "tendencia_ritmo": tendencia_ritmo,
    }


def calcular_estatisticas_gerais(historico_por_musica: dict) -> dict:
    todas_execucoes = []
    musicas_praticadas = 0
    for execucoes in historico_por_musica.values():
        if execucoes:
            musicas_praticadas += 1
            todas_execucoes.extend(execucoes)

    if not todas_execucoes:
        return {
            "musicas_praticadas": 0,
            "total_execucoes": 0,
            "media_geral": 0.0,
            "melhor_score_geral": 0,
        }

    scores = [int(item.get("score", 0)) for item in todas_execucoes]
    return {
        "musicas_praticadas": musicas_praticadas,
        "total_execucoes": len(todas_execucoes),
        "media_geral": round(sum(scores) / len(scores), 1),
        "melhor_score_geral": max(scores),
    }


def carregar_historico_disco() -> dict:
    if not os.path.exists(HISTORICO_PATH):
        return {}
    try:
        with open(HISTORICO_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                return {}
            normalizado = {}
            for k, v in data.items():
                if isinstance(v, list):
                    normalizado[str(k)] = v
                elif isinstance(v, dict) and isinstance(v.get("execucoes"), list):
                    execucoes = v["execucoes"]
                    if len(execucoes) >= 2 and str(execucoes[0].get("timestamp", "")) < str(execucoes[-1].get("timestamp", "")):
                        execucoes = list(reversed(execucoes))
                    normalizado[str(k)] = execucoes
            return normalizado
    except Exception:
        return {}


def salvar_historico_disco(historico: dict):
    try:
        payload = {}
        for chave, execucoes in historico.items():
            if not execucoes:
                continue
            try:
                musica_id = int(chave)
            except ValueError:
                musica_id = execucoes[0].get("musica_id", 0)
            payload[str(chave)] = {
                "musica_id": musica_id,
                "musica": execucoes[0].get("musica", nome_musica(musica_id)),
                "estatisticas": calcular_estatisticas_musica(execucoes),
                "execucoes": execucoes,
            }
        with open(HISTORICO_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        print(f"Erro ao salvar historico: {exc}")


def registrar_execucao(item: dict, historico_por_musica: dict) -> dict:
    chave = str(item.get("musica_id", 0))
    if chave not in historico_por_musica:
        historico_por_musica[chave] = []

    raw_ritmo = item.get("score_ritmo")
    registro = {
        "timestamp": item.get("timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        "musica_id": item.get("musica_id", 0),
        "musica": item.get("musica", nome_musica(item.get("musica_id", 0))),
        "acertos": item.get("acertos", 0),
        "erros": item.get("erros", 0),
        "score": item.get("score", 0),
        "score_ritmo": int(raw_ritmo) if raw_ritmo is not None else None,
        "total": item.get("total", item.get("acertos", 0) + item.get("erros", 0)),
        "classificacao": item.get("classificacao", classificar_desempenho(item.get("score", 0))),
    }

    historico_por_musica[chave].insert(0, registro)
    salvar_historico_disco(historico_por_musica)
    return registro


def classificar_desempenho(score: int) -> str:
    if score >= 95:
        return "Virtuoso! Execução perfeita"
    if score >= 85:
        return "Excelente! Ótima precisão"
    if score >= 70:
        return "Bom! Poucos deslizes"
    if score >= 50:
        return "Satisfatório. Continue praticando"
    return "Precisa treinar mais"


def limpar_texto_avaliacao(texto: str) -> str:
    return re.sub(r"\s*\(Rank [A-Z]\)$", "", texto or "").strip()


def nome_musica(musica_id: int) -> str:
    if 0 <= musica_id < len(NOMES_MUSICAS):
        return NOMES_MUSICAS[musica_id]
    return f"Musica {musica_id}"


def processar_pacote(pacote: bytearray):
    checksum_calc = sum(pacote[1:6]) & 0xFF
    checksum_recv = pacote[6]
    if checksum_calc != checksum_recv:
        return None

    musica_id = pacote[2] & 0x3F
    acertos = pacote[3]
    erros = pacote[4]
    score_ritmo = pacote[5]
    if (acertos == 0 and erros == 0) or score_ritmo > 100 or musica_id >= len(NOMES_MUSICAS):
        return None
    total = acertos + erros
    score = (acertos * 100) // total
    return {
        "musica_id": musica_id,
        "musica": nome_musica(musica_id),
        "acertos": acertos,
        "erros": erros,
        "score": score,
        "score_ritmo": score_ritmo,
        "total": total,
        "classificacao": classificar_desempenho(score),
    }


def serial_reader(porta: str, baud: int, stop_event: threading.Event, fila: queue.Queue):
    try:
        ser = serial.Serial(porta, baudrate=baud, timeout=0.05)
    except Exception as exc:  # pragma: no cover - depende do hardware
        fila.put({"erro": f"Nao foi possivel abrir a porta {porta}: {exc}"})
        return

    pacote = bytearray(7)
    estado = 0

    try:
        while not stop_event.is_set():
            b = ser.read(1)
            if not b:
                continue

            val = b[0]

            if estado == 0:
                if val == 0xAA:
                    pacote[0] = val
                    estado = 1
            elif estado == 1:
                if val == 0xD1:
                    pacote[1] = val
                    estado = 2
                elif val == 0xAA:
                    pacote[0] = val
                    estado = 1
                else:
                    estado = 0
            elif estado in (2, 3, 4, 5):
                pacote[estado] = val
                estado += 1
            elif estado == 6:
                pacote[6] = val
                estado = 0
                resultado = processar_pacote(pacote)
                if resultado is not None:
                    fila.put(resultado)
    finally:
        ser.close()


def listar_portas():
    portas = list(serial.tools.list_ports.comports())
    return [p.device for p in portas]


def encerrar_conexao_serial():
    if st.session_state.stop_event is not None:
        st.session_state.stop_event.set()
    if st.session_state.thread is not None:
        st.session_state.thread.join(timeout=0.2)
    st.session_state.conectado = False
    st.session_state.thread = None
    st.session_state.stop_event = None


def rank_info(score: int) -> tuple[str, str]:
    if score >= 95:
        return "Rank S", "green"
    if score >= 85:
        return "Rank A", "blue"
    if score >= 70:
        return "Rank B", "yellow"
    if score >= 50:
        return "Rank C", "orange"
    return "Rank D", "red"


def build_score_gauge_spec(score: int, is_dark: bool) -> dict:
    """Build a calm, high-contrast ECharts arc gauge for the live performance showcase."""
    if score >= 95:
        accent = "#4FB89C" if is_dark else "#1F6E58"
    elif score >= 85:
        accent = "#6BAAD4" if is_dark else "#245C82"
    elif score >= 70:
        accent = "#D9B44A" if is_dark else "#A16207"
    elif score >= 50:
        accent = "#E09F5A" if is_dark else "#B45309"
    else:
        accent = "#E06C75" if is_dark else "#B43E3E"

    track_color = "#243242" if is_dark else "#DCE7F0"
    value_color = "#E6EDF3" if is_dark else "#132A3E"
    muted_color = "#8FA3B5" if is_dark else "#4B6478"

    return {
        "series": [
            {
                "type": "gauge",
                "startAngle": 205,
                "endAngle": -25,
                "min": 0,
                "max": 100,
                "splitNumber": 4,
                "radius": "92%",
                "center": ["50%", "56%"],
                "progress": {
                    "show": True,
                    "roundCap": True,
                    "width": 16,
                    "itemStyle": {"color": accent},
                },
                "pointer": {"show": False},
                "axisLine": {
                    "roundCap": True,
                    "lineStyle": {"width": 16, "color": [[1, track_color]]},
                },
                "axisTick": {"show": False},
                "splitLine": {
                    "length": 6,
                    "distance": 6,
                    "lineStyle": {"width": 1.5, "color": track_color},
                },
                "axisLabel": {
                    "distance": 16,
                    "color": muted_color,
                    "fontSize": 11,
                },
                "title": {
                    "offsetCenter": [0, "24%"],
                    "fontSize": 13,
                    "color": muted_color,
                },
                "detail": {
                    "valueAnimation": True,
                    "offsetCenter": [0, "-4%"],
                    "fontSize": 34,
                    "fontWeight": 700,
                    "color": value_color,
                    "formatter": "{value}%",
                },
                "data": [{"value": int(score), "name": "Aproveitamento"}],
            }
        ]
    }


def build_evolution_chart_spec(df_evolucao: pd.DataFrame) -> dict:
    """Build an ECharts bar + trend line chart backed by dataset.source."""
    return {
        "dataset": {"source": df_evolucao},
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 44, "right": 20, "top": 40, "bottom": 36},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value", "min": 0, "max": 100, "axisLabel": {"formatter": "{value}%"}},
        "series": [
            {
                "type": "bar",
                "name": "Aproveitamento (%)",
                "encode": {"x": "Execução", "y": "Score (%)", "tooltip": ["Data e hora", "Score (%)", "Acertos", "Erros"]},
                "barMaxWidth": 38,
                "itemStyle": {"borderRadius": [6, 6, 0, 0]},
            },
            {
                "type": "line",
                "name": "Tendência",
                "encode": {"x": "Execução", "y": "Score (%)"},
                "smooth": True,
                "symbolSize": 7,
            },
        ],
    }


def build_rhythm_evolution_chart_spec(df_ritmo: pd.DataFrame, is_dark: bool) -> dict:
    """Build an ECharts bar + trend line chart for the separate FPGA rhythm score."""
    bar_color = "#4FB89C" if is_dark else "#1F6E58"
    line_color = "#9C9CE0" if is_dark else "#5B5EA6"
    return {
        "dataset": {"source": df_ritmo},
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 44, "right": 20, "top": 40, "bottom": 36},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value", "min": 0, "max": 100, "axisLabel": {"formatter": "{value}%"}},
        "series": [
            {
                "type": "bar",
                "name": "Score rítmico (%)",
                "encode": {"x": "Execução", "y": "Score rítmico (%)", "tooltip": ["Data e hora", "Score rítmico (%)", "Aproveitamento (%)"]},
                "barMaxWidth": 38,
                "itemStyle": {"borderRadius": [6, 6, 0, 0], "color": bar_color},
            },
            {
                "type": "line",
                "name": "Tendência rítmica",
                "encode": {"x": "Execução", "y": "Score rítmico (%)"},
                "smooth": True,
                "symbolSize": 7,
                "itemStyle": {"color": line_color},
                "lineStyle": {"color": line_color, "width": 2.5},
            },
        ],
    }


def build_repertoire_chart_spec(df_repertorio: pd.DataFrame) -> dict:
    """Build a horizontal ECharts comparison chart across practiced songs."""
    return {
        "dataset": {"source": df_repertorio},
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {"left": 160, "right": 28, "top": 38, "bottom": 30},
        "xAxis": {"type": "value", "min": 0, "max": 100, "axisLabel": {"formatter": "{value}%"}},
        "yAxis": {"type": "category", "inverse": True},
        "series": [
            {
                "type": "bar",
                "name": "Média (%)",
                "encode": {"x": "Média (%)", "y": "Música", "tooltip": ["Execuções", "Média (%)", "Melhor (%)"]},
                "barMaxWidth": 22,
                "itemStyle": {"borderRadius": [0, 6, 6, 0]},
            },
            {
                "type": "bar",
                "name": "Melhor (%)",
                "encode": {"x": "Melhor (%)", "y": "Música"},
                "barMaxWidth": 22,
                "itemStyle": {"borderRadius": [0, 6, 6, 0]},
            },
        ],
    }


def obter_ultima_execucao(historico_por_musica: dict) -> dict | None:
    todas = [execucao for execucoes in historico_por_musica.values() for execucao in execucoes]
    if not todas:
        return None
    return max(todas, key=lambda item: str(item.get("timestamp", "")))


def init_session_state():
    historico = carregar_historico_disco()
    defaults = {
        "historico_por_musica": historico,
        "ultimo_resultado": obter_ultima_execucao(historico),
        "porta": "",
        "baud": 115200,
        "conectado": False,
        "thread": None,
        "stop_event": None,
        "fila": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def processar_fila_serial() -> bool:
    """Drain queued UART packets and return True if connection status changed."""
    mudou_status = False
    if st.session_state.fila is not None:
        while not st.session_state.fila.empty():
            dado = st.session_state.fila.get()
            if "erro" in dado:
                st.error(dado["erro"], icon=":material/error:")
                encerrar_conexao_serial()
                mudou_status = True
            else:
                res = registrar_execucao(dado, st.session_state.historico_por_musica)
                st.session_state.ultimo_resultado = res
        if not st.session_state.conectado:
            st.session_state.fila = None

    if st.session_state.conectado and (st.session_state.thread is None or not st.session_state.thread.is_alive()):
        encerrar_conexao_serial()
        st.session_state.fila = None
        mudou_status = True

    return mudou_status


def render_live_showcase(ultimo: dict | None, historico_por_musica: dict):
    if ultimo is None:
        with st.container(border=True):
            st.info(
                "Conecte o Piano FPGA pela barra lateral para acompanhar os resultados em tempo real.",
                icon=":material/piano:",
                title="Aguardando primeira execução",
            )
        return

    score = min(max(int(ultimo.get("score", 0)), 0), 100)
    rank_label, rank_color = rank_info(score)
    musica_id = str(ultimo.get("musica_id", 0))
    stats_musica = calcular_estatisticas_musica(historico_por_musica.get(musica_id, []))
    is_dark = st.context.theme.type == "dark"

    with st.container(border=True):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            with st.container(gap=None):
                st.subheader(ultimo["musica"], icon=":material/music_note:")
                st.caption(f"Última execução registrada em {ultimo.get('timestamp', '-')}")
            st.badge(rank_label, icon=":material/award_star:", color=rank_color)

        col_gauge, col_details = st.columns([1.0, 1.35], vertical_alignment="center", gap="large")
        with col_gauge:
            st.echarts_chart(
                build_score_gauge_spec(score, is_dark),
                height=255,
                key="live_score_gauge",
                alt=f"Medidor circular de aproveitamento da execução de {ultimo['musica']}: {score}%, {rank_label}",
            )

        with col_details:
            if stats_musica["total_execucoes"] > 1:
                diff_media = round(score - stats_musica["media_score"], 1)
                delta_media = 0 if diff_media == 0 else f"{diff_media:+.1f}%"
                desc_media = "vs. média da música"
            else:
                delta_media = 0
                desc_media = "primeira execução"

            raw_ritmo = ultimo.get("score_ritmo")
            score_ritmo = min(max(int(raw_ritmo), 0), 100) if raw_ritmo is not None else None
            media_ritmo = stats_musica["media_ritmo"]
            melhor_ritmo = stats_musica["melhor_ritmo"]

            if score_ritmo is not None and media_ritmo is not None and stats_musica["total_execucoes"] > 1:
                diff_ritmo = round(score_ritmo - media_ritmo, 1)
                delta_ritmo = 0 if diff_ritmo == 0 else f"{diff_ritmo:+.1f}%"
                desc_ritmo = "vs. média rítmica"
            elif score_ritmo is not None:
                delta_ritmo = 0
                desc_ritmo = "precisão + ritmo (FPGA)"
            else:
                delta_ritmo = 0
                desc_ritmo = "sem dado rítmico"

            with st.grid(2, gap="small"):
                st.metric(
                    "Acertos",
                    ultimo["acertos"],
                    icon=":material/check_circle:",
                    border=True,
                    height="stretch",
                )
                st.metric(
                    "Erros",
                    ultimo["erros"],
                    icon=":material/cancel:",
                    border=True,
                    height="stretch",
                )
                st.metric(
                    "Total de notas",
                    ultimo["total"],
                    icon=":material/library_music:",
                    border=True,
                    height="stretch",
                )
                st.metric(
                    "Média da música",
                    f"{stats_musica['media_score']}%",
                    delta=delta_media,
                    delta_description=desc_media,
                    icon=":material/trending_up:",
                    border=True,
                    height="stretch",
                )
                st.metric(
                    "Score rítmico",
                    f"{score_ritmo}%" if score_ritmo is not None else "-",
                    delta=delta_ritmo,
                    delta_description=desc_ritmo,
                    icon=":material/graphic_eq:",
                    border=True,
                    height="stretch",
                )
                st.metric(
                    "Média rítmica",
                    f"{media_ritmo}%" if media_ritmo is not None else "-",
                    delta=0,
                    delta_description=f"melhor: {melhor_ritmo}%" if melhor_ritmo is not None else "sem histórico rítmico",
                    icon=":material/speed:",
                    border=True,
                    height="stretch",
                )

            st.caption(f"Avaliação pedagógica (notas): {limpar_texto_avaliacao(ultimo['classificacao'])}")


def render_song_history_section(historico_por_musica: dict, ultimo_resultado: dict | None):
    musicas_com_historico = [int(k) for k, v in historico_por_musica.items() if v]
    if not musicas_com_historico:
        st.caption("Nenhum histórico registrado ainda. Execute uma música no Piano FPGA para iniciar o acompanhamento.")
        return

    opcoes_musica = sorted(musicas_com_historico)
    idx_default = 0
    if ultimo_resultado is not None:
        ultimo_id = ultimo_resultado.get("musica_id")
        if ultimo_id in opcoes_musica:
            idx_default = opcoes_musica.index(ultimo_id)

    musica_sel_id = st.selectbox(
        "Selecione a música para analisar",
        opcoes_musica,
        index=idx_default,
        key="musica_selecionada",
        format_func=lambda mid: f"{mid:02d} — {nome_musica(mid)} ({len(historico_por_musica[str(mid)])} execuções)",
    )

    lista_execucoes = historico_por_musica.get(str(musica_sel_id), [])
    if not lista_execucoes:
        return

    stats_musica = calcular_estatisticas_musica(lista_execucoes)
    execucoes_cronologicas = list(reversed(lista_execucoes))
    scores_cronologicos = [int(item.get("score", 0)) for item in execucoes_cronologicas]

    tendencia = stats_musica["tendencia"]
    if len(lista_execucoes) > 1:
        delta_tendencia = 0 if tendencia == 0 else f"{tendencia:+.1f}%"
        desc_tendencia = "vs. média anterior"
    else:
        delta_tendencia = 0
        desc_tendencia = "primeira execução"

    with st.grid(4, gap="medium"):
        st.metric(
            "Execuções registradas",
            stats_musica["total_execucoes"],
            delta=0,
            delta_description="histórico completo",
            chart_data=scores_cronologicos if len(scores_cronologicos) >= 2 else None,
            chart_type="bar",
            icon=":material/history:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Média da música",
            f"{stats_musica['media_score']}%",
            delta=delta_tendencia,
            delta_description=desc_tendencia,
            chart_data=scores_cronologicos if len(scores_cronologicos) >= 2 else None,
            chart_type="area",
            icon=":material/analytics:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Melhor aproveitamento",
            f"{stats_musica['melhor_score']}%",
            delta=0,
            delta_description=rank_info(stats_musica["melhor_score"])[0],
            icon=":material/trophy:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Taxa de acerto",
            f"{stats_musica['taxa_acerto_media']}%",
            delta=0,
            delta_description=f"{stats_musica['total_acertos']} acertos / {stats_musica['total_erros']} erros",
            icon=":material/check_circle:",
            border=True,
            height="stretch",
        )

    df_evolucao = pd.DataFrame(
        [
            {
                "Execução": f"#{idx + 1}",
                "Data e hora": item.get("timestamp", "-"),
                "Score (%)": int(item.get("score", 0)),
                "Acertos": int(item.get("acertos", 0)),
                "Erros": int(item.get("erros", 0)),
            }
            for idx, item in enumerate(execucoes_cronologicas)
        ]
    )

    df_ritmo = pd.DataFrame(
        [
            {
                "Execução": f"#{idx + 1}",
                "Data e hora": item.get("timestamp", "-"),
                "Score rítmico (%)": int(item["score_ritmo"]),
                "Aproveitamento (%)": int(item.get("score", 0)),
            }
            for idx, item in enumerate(execucoes_cronologicas)
            if item.get("score_ritmo") is not None
        ]
    )

    is_dark = st.context.theme.type == "dark"
    col_aprov, col_ritmo = st.columns(2, gap="medium")
    with col_aprov:
        with st.container(border=True):
            st.markdown(f"**Evolução do aproveitamento — {nome_musica(musica_sel_id)}**")
            st.echarts_chart(
                build_evolution_chart_spec(df_evolucao),
                height=290,
                key="song_evolution_chart",
                alt=f"Evolução do aproveitamento nas últimas {len(df_evolucao)} execuções de {nome_musica(musica_sel_id)}",
            )

    with col_ritmo:
        with st.container(border=True):
            st.markdown(f"**Evolução do score rítmico — {nome_musica(musica_sel_id)}**")
            if not df_ritmo.empty:
                st.echarts_chart(
                    build_rhythm_evolution_chart_spec(df_ritmo, is_dark),
                    height=290,
                    key="song_rhythm_evolution_chart",
                    alt=f"Evolução do score rítmico nas últimas {len(df_ritmo)} execuções de {nome_musica(musica_sel_id)}",
                )
            else:
                st.info(
                    "As execuções salvas para esta música ainda não possuem registro de score rítmico.",
                    icon=":material/info:",
                )

    tabela_df = pd.DataFrame(
        [
            {
                "Data e hora": pd.to_datetime(item.get("timestamp"), errors="coerce"),
                "Acertos": int(item.get("acertos", 0)),
                "Erros": int(item.get("erros", 0)),
                "Score": int(item.get("score", 0)),
                "Score rítmico": int(item["score_ritmo"]) if item.get("score_ritmo") is not None else None,
                "Rank": [rank_info(int(item.get("score", 0)))[0]],
                "Avaliação": limpar_texto_avaliacao(
                    item.get("classificacao", classificar_desempenho(int(item.get("score", 0))))
                ),
            }
            for item in lista_execucoes
        ]
    )

    st.dataframe(
        tabela_df,
        hide_index=True,
        width="stretch",
        key="df_historico_musica",
        alt=f"Histórico das últimas execuções de {nome_musica(musica_sel_id)}",
        column_config={
            "Data e hora": st.column_config.DatetimeColumn("Data e hora", format="DD/MM/YYYY HH:mm"),
            "Acertos": st.column_config.NumberColumn("Acertos", format="%d"),
            "Erros": st.column_config.NumberColumn("Erros", format="%d"),
            "Score": st.column_config.ProgressColumn("Aproveitamento", format="%d%%", min_value=0, max_value=100),
            "Score rítmico": st.column_config.ProgressColumn("Score rítmico", format="%d%%", min_value=0, max_value=100),
            "Rank": st.column_config.MultiselectColumn(
                "Rank",
                options=RANK_OPTIONS,
                color=RANK_BADGE_COLORS,
            ),
            "Avaliação": st.column_config.TextColumn("Avaliação"),
        },
    )


def render_repertoire_overview(historico_por_musica: dict):
    musicas_com_historico = [int(k) for k, v in historico_por_musica.items() if v]
    if not musicas_com_historico:
        st.info(
            "Ainda não há músicas registradas no histórico. Conecte o Piano FPGA e execute uma música para iniciar.",
            icon=":material/library_music:",
            title="Repertório vazio",
        )
        return

    stats_gerais = calcular_estatisticas_gerais(historico_por_musica)
    with st.grid(4, gap="medium"):
        st.metric(
            "Músicas praticadas",
            stats_gerais["musicas_praticadas"],
            icon=":material/library_music:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Execuções salvas",
            stats_gerais["total_execucoes"],
            icon=":material/history:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Média geral",
            f"{stats_gerais['media_geral']}%",
            icon=":material/analytics:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Recorde geral",
            f"{stats_gerais['melhor_score_geral']}%",
            icon=":material/trophy:",
            border=True,
            height="stretch",
        )

    linhas = []
    for mid in sorted(musicas_com_historico):
        execucoes = historico_por_musica[str(mid)]
        stats = calcular_estatisticas_musica(execucoes)
        linhas.append(
            {
                "Música": nome_musica(mid),
                "Execuções": stats["total_execucoes"],
                "Média (%)": stats["media_score"],
                "Melhor (%)": stats["melhor_score"],
                "Média rítmica (%)": stats["media_ritmo"],
                "Taxa de acerto (%)": stats["taxa_acerto_media"],
                "Melhor Rank": [rank_info(stats["melhor_score"])[0]],
            }
        )

    df_rep = pd.DataFrame(linhas).sort_values(by=["Média (%)", "Melhor (%)"], ascending=[False, False]).reset_index(drop=True)

    with st.container(border=True):
        st.markdown("**Comparação de desempenho por música**")
        chart_height = max(240, min(460, 75 + len(df_rep) * 46))
        st.echarts_chart(
            build_repertoire_chart_spec(df_rep),
            height=chart_height,
            key="repertoire_comparison_chart",
            alt="Comparação da média e do melhor aproveitamento entre as músicas praticadas",
        )

    st.dataframe(
        df_rep,
        hide_index=True,
        width="stretch",
        key="df_repertorio",
        alt="Resumo consolidado de todas as músicas praticadas",
        column_config={
            "Música": st.column_config.TextColumn("Música"),
            "Execuções": st.column_config.NumberColumn("Execuções", format="%d"),
            "Média (%)": st.column_config.ProgressColumn("Média", format="%.1f%%", min_value=0, max_value=100),
            "Melhor (%)": st.column_config.ProgressColumn("Melhor", format="%d%%", min_value=0, max_value=100),
            "Média rítmica (%)": st.column_config.ProgressColumn("Média rítmica", format="%.1f%%", min_value=0, max_value=100),
            "Taxa de acerto (%)": st.column_config.NumberColumn("Taxa de acerto", format="%.1f%%"),
            "Melhor Rank": st.column_config.MultiselectColumn(
                "Melhor Rank",
                options=RANK_OPTIONS,
                color=RANK_BADGE_COLORS,
            ),
        },
    )


st.set_page_config(
    page_title="Piano FPGA — Modo aprendizado",
    page_icon=":material/piano:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

init_session_state()

st.title("Piano FPGA — Modo aprendizado", icon=":material/piano:")
st.caption("Acompanhamento sensorial e musical em tempo real do aprendizado na FPGA.")

portas = listar_portas()

with st.sidebar:
    st.header("Conexão serial", icon=":material/usb:")
    if st.session_state.conectado:
        st.badge(f"Conectado ({st.session_state.porta})", icon=":material/check_circle:", color="green")
    else:
        st.badge("Aguardando conexão", icon=":material/usb_off:", color="gray")

    porta_selecionada = st.selectbox(
        "Porta serial",
        portas if portas else ["Nenhuma porta detectada"],
        index=0,
        key="porta_select",
        disabled=not portas,
    )
    st.session_state.porta = porta_selecionada if portas else ""
    st.session_state.baud = int(
        st.number_input(
            "Baud rate",
            min_value=9600,
            max_value=230400,
            value=int(st.session_state.baud),
            step=9600,
            key="baud_input",
        )
    )

    with st.container(horizontal=True):
        if st.button(
            "Conectar",
            key="btn_conectar",
            type="primary",
            icon=":material/link:",
            width="stretch",
            disabled=not portas or st.session_state.conectado,
        ):
            if st.session_state.thread and st.session_state.thread.is_alive():
                st.toast("Já existe uma conexão serial ativa.", icon=":material/warning:")
            else:
                fila = queue.Queue()
                stop_event = threading.Event()
                thread = threading.Thread(
                    target=serial_reader,
                    args=(st.session_state.porta, st.session_state.baud, stop_event, fila),
                    daemon=True,
                )
                thread.start()
                st.session_state.fila = fila
                st.session_state.stop_event = stop_event
                st.session_state.thread = thread
                st.session_state.conectado = True
                st.toast(f"Conectado em {st.session_state.porta}", icon=":material/check_circle:")
                st.rerun()

        if st.button(
            "Desconectar",
            key="btn_desconectar",
            icon=":material/link_off:",
            width="stretch",
            disabled=not st.session_state.conectado,
        ):
            encerrar_conexao_serial()
            st.toast("Conexão serial encerrada.", icon=":material/link_off:")
            st.rerun()

    if not portas:
        st.caption(":material/info: Nenhuma porta serial detectada no computador.")

    st.subheader("Dados e histórico", icon=":material/tune:")
    if st.button("Limpar histórico", key="btn_limpar", icon=":material/delete_outline:", width="stretch"):
        st.session_state.historico_por_musica = {}
        st.session_state.ultimo_resultado = None
        salvar_historico_disco({})
        st.toast("Histórico limpo.", icon=":material/delete_outline:")

    st.caption(f"Persistência: `{os.path.basename(HISTORICO_PATH)}`")


@st.fragment(run_every=0.5 if st.session_state.conectado else None)
def render_workspace():
    if processar_fila_serial():
        st.rerun()

    view_mode = st.segmented_control(
        "Área de visualização",
        options=["Última execução e música", "Visão geral do repertório"],
        default="Última execução e música",
        key="view_mode",
        label_visibility="collapsed",
    )
    active_view = view_mode or "Última execução e música"

    if active_view == "Última execução e música":
        render_live_showcase(st.session_state.ultimo_resultado, st.session_state.historico_por_musica)
        st.subheader("Histórico e evolução por música", icon=":material/analytics:")
        render_song_history_section(st.session_state.historico_por_musica, st.session_state.ultimo_resultado)
    else:
        render_repertoire_overview(st.session_state.historico_por_musica)


render_workspace()
