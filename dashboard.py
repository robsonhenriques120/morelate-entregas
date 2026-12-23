from datetime import datetime
from zoneinfo import ZoneInfo
import gspread
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Morelate - Torre de Controle", page_icon="📊", layout="wide")

# ==============================================================================
# 📋 LISTAS OFICIAIS DE MOTORISTAS
# ==============================================================================
MOTORISTAS_MORELATE = [
    "ALEXANDRE",
    "EVALDO",
    "NIVALDO",
    "PAULO",
    "MAURICIO",
    "RAMON",
    "RICARDO",
]

MOTORISTAS_AGREGADOS = [
    "QUT 1B82 - CREMILDA",
    "QPQ 6C07 - FELIPE",
    "DZZ 8077 - FELIPE",
    "UQK 9G88 - GABRIEL",
    "FYW 4D53 - GABRIEL",
    "GFV 6F29 - JOALDO",
    "GKA 4135 - JONATHAN",
    "EFV 7A69 - LEONARDO",
    "GIU 7299 - LEONARDO",
    "EVT 2J48 - MARCELO",
    "REO 8I75 - MATEUS",
    "FYI 2C21 - MICAEL",
    "EJH 2A35 - PAULO",
    "MIJ 4D49 - RICARDO",
    "EMQ 4J42 - RICHELLY",
    "RNV 8D38 - JOSE CARLOS",
    "ETJ 0F18 - RODRIGO",
    "RTZ 1C01 - RODRIGO M",
    "IPS 5G83 - JOSE CARLOS",
    "GZT 2E21 - VITOR",
]
# ==============================================================================

MAPA_PLACA_AGREGADO = {}
for item in MOTORISTAS_AGREGADOS:
    if " - " in item:
        placa_limpa = item.split(" - ")[0].replace(" ", "").replace("-", "").upper()
        MAPA_PLACA_AGREGADO[placa_limpa] = item

if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    col1, col2, col3 = st.columns([1, 1.5, 1])
    with col2:
        st.markdown("<h2 style='text-align: center; color: #0B6E31;'>🔒 Torre de Controle Morelate</h2>", unsafe_allow_html=True)
        st.info("Acesso restrito à Gestão e Logística. Digite a senha para visualizar o painel ao vivo.")
        senha_digitada = st.text_input("Senha de acesso:", value="", type="password", autocomplete="new-password", key="campo_senha_gestor")
        if st.button("Entrar no Painel", use_container_width=True):
            senha_correta = st.secrets.get("SENHA_GESTOR", "morelate2026")
            if senha_digitada == senha_correta:
                st.session_state.autenticado = True
                st.rerun()
            else:
                st.error("❌ Senha incorreta.")
    st.stop()

st.markdown("""
    <style>
    .top-banner {
        background-color: #0B6E31;
        padding: 16px 24px;
        border-radius: 12px;
        color: white;
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 20px;
    }
    </style>
""", unsafe_allow_html=True)

# parte 2

@st.cache_resource
def conectar_planilha():
    credenciais_dict = dict(st.secrets["connections"]["gsheets"])
    cliente = gspread.service_account_from_dict(credenciais_dict)
    # Conectado à planilha nova base_entregas_morelate_v2
    return cliente.open_by_key("1DaKQFuGjk8gfxGPp4ekSIr49Uj_RD68U6-xD0xBlVVs")

def limpar_nf(serie):
    return serie.fillna("").astype(str).str.replace(r"\.0$", "", regex=True).str.strip().str.lstrip("0")

def classificar_motorista(row):
    mot_app = str(row.get("Motorista_App", "")).strip().upper()
    mot_jacsys = str(row.get("Motorista", "")).strip().upper()
    placa_jacsys = str(row.get("Placa", "")).replace(" ", "").replace("-", "").strip().upper()

    if mot_app in MOTORISTAS_AGREGADOS:
        return "🚚 Agregado", mot_app
    if mot_app in MOTORISTAS_MORELATE:
        return "🏢 Frota Morelate", mot_app
    if placa_jacsys in MAPA_PLACA_AGREGADO:
        return "🚚 Agregado", MAPA_PLACA_AGREGADO[placa_jacsys]

    for item_ag in MOTORISTAS_AGREGADOS:
        nome_ag = item_ag.split(" - ")[1].strip().upper() if " - " in item_ag else item_ag
        if nome_ag and nome_ag in mot_jacsys:
            return "🚚 Agregado", item_ag

    for mot_casa in MOTORISTAS_MORELATE:
        if mot_casa in mot_jacsys:
            return "🏢 Frota Morelate", mot_casa

    return "📦 Outros / Transportadora", mot_jacsys if mot_jacsys else "Não informado"

def renderizar_aba1(df_cruzado):
    col_f1, col_f2, col_f3 = st.columns([1, 1.5, 1])
    with col_f1:
        tipo_sel = st.selectbox("🏷️ Categoria da Frota:", ["Todos", "🏢 Frota Morelate", "🚚 Agregado"])
    with col_f2:
        if tipo_sel == "🏢 Frota Morelate":
            lista_mots = ["Todos"] + MOTORISTAS_MORELATE
        elif tipo_sel == "🚚 Agregado":
            lista_mots = ["Todos"] + MOTORISTAS_AGREGADOS
        else:
            lista_mots = ["Todos"] + MOTORISTAS_MORELATE + MOTORISTAS_AGREGADOS
        mot_sel = st.selectbox("👤 Filtrar por Motorista:", lista_mots)
    with col_f3:
        placas = ["Todas"] + sorted(df_cruzado["Placa"].unique().tolist())
        placa_sel = st.selectbox("🚚 Filtrar por Placa:", placas)

    df_aba1 = df_cruzado.copy()
    if tipo_sel != "Todos":
        df_aba1 = df_aba1[df_aba1["Categoria"] == tipo_sel]
    if mot_sel != "Todos":
        df_aba1 = df_aba1[df_aba1["Motorista_Oficial"] == mot_sel]
    if placa_sel != "Todas":
        df_aba1 = df_aba1[df_aba1["Placa"] == placa_sel]

    total_romaneio = len(df_aba1)
    qtd_entregues = len(df_aba1[df_aba1["Situacao_Atual"] == "🟢 Entregue OK"])
    qtd_recusadas = len(df_aba1[df_aba1["Situacao_Atual"] == "🔴 Recusada / Cancelada"])
    qtd_faltantes = len(df_aba1[df_aba1["Situacao_Atual"] == "⏳ Faltante (Em Rota)"])
    perc_concluido = ((qtd_entregues + qtd_recusadas) / total_romaneio * 100) if total_romaneio > 0 else 0

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("📋 Total Romaneio", total_romaneio)
    k2.metric("🟢 Entregues", qtd_entregues)
    k3.metric("🔴 Recusadas", qtd_recusadas)
    k4.metric("⏳ Faltantes", qtd_faltantes)
    k5.metric("📈 Progresso Rota", f"{perc_concluido:.1f}%")

    st.divider()
    st.subheader("🚛 Status da Rota por Motorista / Placa")
    resumo_motorista = df_aba1.groupby(["Categoria", "Motorista_Oficial", "Placa"]).agg(
        Total_NFs=("NF", "count"),
        Entregues=("Situacao_Atual", lambda x: (x == "🟢 Entregue OK").sum()),
        Recusadas=("Situacao_Atual", lambda x: (x == "🔴 Recusada / Cancelada").sum()),
        Faltantes=("Situacao_Atual", lambda x: (x == "⏳ Faltante (Em Rota)").sum()),
    ).reset_index().rename(columns={"Motorista_Oficial": "Motorista"})

    resumo_motorista["% Concluído"] = ((resumo_motorista["Entregues"] + resumo_motorista["Recusadas"]) / resumo_motorista["Total_NFs"] * 100).round(1)
    resumo_motorista["App Ativo?"] = resumo_motorista.apply(lambda r: "✅ Sim" if (r["Entregues"] + r["Recusadas"]) > 0 else "⚪ Sem baixas", axis=1)
    st.dataframe(resumo_motorista, use_container_width=True, hide_index=True)

    st.subheader("🔍 Detalhamento das Notas (Filtro por Situação)")
    filtro_sit = st.radio("Mostrar notas:", ["⏳ Apenas Faltantes", "🔴 Apenas Recusadas", "🟢 Apenas Entregues", "📋 Todas"], horizontal=True)
    df_detalhe = df_aba1.copy()
    if filtro_sit == "⏳ Apenas Faltantes":
        df_detalhe = df_detalhe[df_detalhe["Situacao_Atual"] == "⏳ Faltante (Em Rota)"]
    elif filtro_sit == "🔴 Apenas Recusadas":
        df_detalhe = df_detalhe[df_detalhe["Situacao_Atual"] == "🔴 Recusada / Cancelada"]
    elif filtro_sit == "🟢 Apenas Entregues":
        df_detalhe = df_detalhe[df_detalhe["Situacao_Atual"] == "🟢 Entregue OK"]

    colunas_exibir = ["Categoria", "Placa", "Motorista_Oficial", "NF", "Cliente", "Bairro", "Cidade", "Situacao_Atual", "Motivo_Real"]
    colunas_validas = [c for c in colunas_exibir if c in df_detalhe.columns]
    st.dataframe(df_detalhe[colunas_validas].rename(columns={"Motorista_Oficial": "Motorista"}), use_container_width=True, hide_index=True)

    # parte 3

def renderizar_aba2(df_entregas, fuso_br):
    if df_entregas.empty:
        st.warning("Aguardando os primeiros registros na aba 'Entregas'...")
        return
    df_entregas["Motorista"] = df_entregas["Motorista"].fillna("Não informado").astype(str).str.strip()
    col_obs = "Observações" if "Observações" in df_entregas.columns else ("Observacao" if "Observacao" in df_entregas.columns else None)
    if col_obs:
        df_entregas["Observações"] = df_entregas[col_obs].fillna("").astype(str).str.strip()

    hoje_str = datetime.now(fuso_br).strftime("%d/%m/%Y")
    col_filtro1, col_filtro2 = st.columns([1, 3])
    with col_filtro1:
        apenas_hoje = st.toggle("📅 Filtrar apenas baixas de HOJE", value=False)

    df_filtrado = df_entregas[df_entregas["Data_Hora"].astype(str).str.startswith(hoje_str)] if apenas_hoje else df_entregas
    total = len(df_filtrado)
    entregues = len(df_filtrado[df_filtrado["Status"].str.contains("Entregue")])
    recusados = len(df_filtrado[df_filtrado["Status"].str.contains("Cancelado")])
    taxa_sucesso = (entregues / total * 100) if total > 0 else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("📦 Total de Baixas", total)
    c2.metric("🟢 Entregues OK", entregues)
    c3.metric("🔴 Cancelados / Recusados", recusados)
    c4.metric("🎯 Taxa de Sucesso", f"{taxa_sucesso:.1f}%")

    st.divider()
    g1, g2 = st.columns(2)
    with g1:
        st.subheader("⚠️ Motivos de Cancelamento / Recusa")
        df_recusas = df_filtrado[df_filtrado["Status"].str.contains("Cancelado")]
        if not df_recusas.empty:
            col_mot = "Motivo_Real" if "Motivo_Real" in df_recusas.columns else "Motivo"
            contagem_motivos = df_recusas[col_mot].value_counts().reset_index()
            contagem_motivos.columns = ["Motivo", "Quantidade"]
            fig_motivos = px.bar(contagem_motivos, x="Quantidade", y="Motivo", orientation="h", text="Quantidade", color_discrete_sequence=["#D9381E"])
            fig_motivos.update_layout(yaxis={"categoryorder": "total ascending"}, xaxis_title="", yaxis_title="", height=360, margin=dict(l=0, r=20, t=10, b=0))
            st.plotly_chart(fig_motivos, use_container_width=True)
        else:
            st.success("Nenhuma recusa registrada neste período!")

    with g2:
        st.subheader("🚛 Desempenho por Motorista / Placa")
        contagem_mot = df_filtrado.groupby(["Motorista", "Status"]).size().reset_index(name="Qtd")
        fig_mot = px.bar(contagem_mot, x="Motorista", y="Qtd", color="Status", barmode="group", text="Qtd", color_discrete_map={"🟢 Pedido Entregue OK": "#0B6E31", "🔴 Cancelado / Recusado": "#D9381E"})
        fig_mot.update_layout(xaxis_title="", yaxis_title="", legend_title="", height=360, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig_mot, use_container_width=True)

    st.subheader("🚨 Últimas Notas Recusadas (Para Ação Imediata)")
    ultimas_recusas = df_filtrado[df_filtrado["Status"].str.contains("Cancelado")].tail(10)
    if not ultimas_recusas.empty:
        st.dataframe(ultimas_recusas.iloc[::-1], use_container_width=True, hide_index=True)
    else:
        st.info("Nenhuma ocorrência de recusa registrada até o momento.")

@st.fragment(run_every=30)
def painel_ao_vivo():
    planilha = conectar_planilha()
    df_entregas = pd.DataFrame(planilha.worksheet("Entregas").get_all_records())
    try:
        df_jacsys = pd.DataFrame(planilha.worksheet("Romaneio_Jacsys").get_all_records())
    except Exception:
        df_jacsys = pd.DataFrame()

    fuso_br = ZoneInfo("America/Sao_Paulo")
    agora = datetime.now(fuso_br).strftime("%d/%m/%Y %H:%M:%S")
    st.markdown(f"""<div class="top-banner"><div><h2 style="margin:0; color:white;">🚛 Torre de Controle - Entregas Morelate</h2><p style="margin:0; color:#D9F2E2;">Monitoramento em tempo real: Romaneio Jacsys x App Motorista</p></div><div style="text-align:right;"><span style="background:#085224; padding:8px 14px; border-radius:8px; font-weight:bold; color:white;">🟢 AO VIVO • Atualizado às {agora}</span></div></div>""", unsafe_allow_html=True)

    aba1, aba2 = st.tabs(["📊 Acompanhamento ao Vivo (Jacsys x App)", "📈 Histórico & Gráficos de Recusa"])

    with aba1:
        if df_jacsys.empty:
            st.warning("Aguardando dados na aba 'Romaneio_Jacsys' da planilha...")
        else:
            df_jacsys["NF_Limpa"] = limpar_nf(df_jacsys["NF"])
            df_jacsys["Motorista"] = df_jacsys["Motorista"].fillna("").astype(str).str.strip()
            df_jacsys["Placa"] = df_jacsys["Placa"].fillna("Sem Placa").replace("", "Sem Placa").astype(str).str.strip()
            df_jacsys["Cliente"] = df_jacsys["Cliente"].fillna("").astype(str).str.strip()
            df_jacsys["Bairro"] = df_jacsys["Bairro"].fillna("").astype(str).str.strip()
            df_jacsys["Cidade"] = df_jacsys["Cidade"].fillna("").astype(str).str.strip()

            if not df_entregas.empty:
                df_entregas["NF_Limpa"] = limpar_nf(df_entregas["Nota_Fiscal"])
                df_entregas["Status"] = df_entregas["Status"].astype(str).str.strip()
                col_mot = "Motivo_Real" if "Motivo_Real" in df_entregas.columns else "Motivo"
                df_entregas["Motivo_Real"] = df_entregas[col_mot].fillna("N/A").astype(str).str.strip()
                df_entregas["Motorista_App"] = df_entregas["Motorista"].fillna("").astype(str).str.strip()
                baixas_unicas = df_entregas.drop_duplicates(subset=["NF_Limpa"], keep="last")
            else:
                baixas_unicas = pd.DataFrame(columns=["NF_Limpa", "Status", "Motivo_Real", "Motorista_App"])

            df_cruzado = pd.merge(df_jacsys, baixas_unicas[["NF_Limpa", "Status", "Motivo_Real", "Motorista_App"]], on="NF_Limpa", how="left")

            classificacao = df_cruzado.apply(classificar_motorista, axis=1)
            df_cruzado["Categoria"] = [c[0] for c in classificacao]
            df_cruzado["Motorista_Oficial"] = [c[1] for c in classificacao]

            def definir_situacao(status):
                if pd.isna(status) or status == "":
                    return "⏳ Faltante (Em Rota)"
                elif "Entregue" in status:
                    return "🟢 Entregue OK"
                elif "Cancelado" in status:
                    return "🔴 Recusada / Cancelada"
                return status

            df_cruzado["Situacao_Atual"] = df_cruzado["Status"].apply(definir_situacao)
            renderizar_aba1(df_cruzado)

    with aba2:
        renderizar_aba2(df_entregas, fuso_br)

painel_ao_vivo()
