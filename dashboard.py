from datetime import datetime
from zoneinfo import ZoneInfo
import gspread
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(
    page_title="Morelate - Torre de Controle", page_icon="📊", layout="wide"
)

# --- TRAVA DE SEGURANÇA PARA O GESTOR ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    col1, col2, col3 = st.columns([1, 1.5, 1])
    with col2:
        st.markdown(
            "<h2 style='text-align: center; color: #0B6E31;'>🔒 Torre de Controle Morelate</h2>",
            unsafe_allow_html=True,
        )
        st.info(
            "Acesso restrito à Gestão e Logística. Digite a senha para visualizar o painel ao vivo."
        )
        senha_digitada = st.text_input(
            "Senha de acesso:",
            value="",
            type="password",
            autocomplete="new-password",
            key="campo_senha_gestor",
        )

        if st.button("Entrar no Painel", use_container_width=True):
            senha_correta = st.secrets.get("SENHA_GESTOR", "morelate2026")
            if senha_digitada == senha_correta:
                st.session_state.autenticado = True
                st.rerun()
            else:
                st.error("❌ Senha incorreta.")
    st.stop()

# --- ESTILO VISUAL EXECUTIVO ORIGINAL ---
st.markdown(
    """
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
    """,
    unsafe_allow_html=True,
)


# Conexão direta retornando a planilha completa (para acessar as 2 abas)
@st.cache_resource
def conectar_planilha():
    credenciais_dict = dict(st.secrets["connections"]["gsheets"])
    cliente = gspread.service_account_from_dict(credenciais_dict)
    return cliente.open_by_key("1I3V8UxkeQyP1tO7TZIVbQk7HQrxv-FSsz5l3ChCMsV4")

    # --- FUNÇÃO DE LIMPEZA DE NOTA FISCAL ---
def limpar_nf(serie):
    return (
        serie.fillna("")
        .astype(str)
        .str.replace(r"\.0$", "", regex=True)
        .str.strip()
        .str.lstrip("0") # Remove zeros à esquerda para garantir o cruzamento exato
    )

# Atualização automática a cada 30 segundos
@st.fragment(run_every=30)
def painel_ao_vivo():
    planilha = conectar_planilha()
    
    # Lendo as duas abas
    df_entregas = pd.DataFrame(planilha.worksheet("Entregas").get_all_records())
    df_jacsys = pd.DataFrame(planilha.worksheet("Romaneio_Jacsys").get_all_records())

    fuso_br = ZoneInfo("America/Sao_Paulo")
    agora = datetime.now(fuso_br).strftime("%d/%m/%Y %H:%M:%S")

    st.markdown(
        f"""
        <div class="top-banner">
            <div>
                <h2 style="margin:0; color:white;">🚛 Torre de Controle - Entregas Morelate</h2>
                <p style="margin:0; color:#D9F2E2;">Monitoramento em tempo real: Romaneio Jacsys x App Motorista</p>
            </div>
            <div style="text-align:right;">
                <span style="background:#085224; padding:8px 14px; border-radius:8px; font-weight:bold; color:white;">
                    🟢 AO VIVO • Atualizado às {agora}
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if df_jacsys.empty:
        st.warning("Aguardando dados na aba 'Romaneio_Jacsys'...")
        return

    # Padronizando colunas do Jacsys
    df_jacsys["NF_Limpa"] = limpar_nf(df_jacsys["NF"])
    df_jacsys["Motorista"] = df_jacsys["Motorista"].fillna("Não informado").astype(str).str.strip()
    df_jacsys["Transporte"] = df_jacsys["Transporte"].fillna("").astype(str).str.strip()
    df_jacsys["Cliente"] = df_jacsys["Cliente"].fillna("").astype(str).str.strip()
    df_jacsys["Bairro"] = df_jacsys["Bairro"].fillna("").astype(str).str.strip()
    df_jacsys["Cidade"] = df_jacsys["Cidade"].fillna("").astype(str).str.strip()

    # Padronizando colunas das Baixas do App (Entregas)
    if not df_entregas.empty:
        df_entregas["NF_Limpa"] = limpar_nf(df_entregas["Nota_Fiscal"])
        df_entregas["Status"] = df_entregas["Status"].astype(str).str.strip()
        df_entregas["Motivo_Real"] = df_entregas["Motivo_Real"].fillna("N/A").astype(str).str.strip()
        # Se a NF foi bipada mais de uma vez, mantém a baixa mais recente
        baixas_unicas = df_entregas.drop_duplicates(subset=["NF_Limpa"], keep="last")
    else:
        baixas_unicas = pd.DataFrame(columns=["NF_Limpa", "Status", "Motivo_Real", "Data_Hora", "Observações"])

    # Cruzamento (Left Join: Tudo que saiu no Jacsys + o que já foi baixado no App)
    df_cruzado = pd.merge(
        df_jacsys,
        baixas_unicas[["NF_Limpa", "Status", "Motivo_Real"]],
        on="NF_Limpa",
        how="left",
    )

    # Classificando a situação de cada nota do romaneio
    def definir_situacao(status):
        if pd.isna(status) or status == "":
            return "⏳ Faltante (Em Rota)"
        elif "Entregue" in status:
            return "🟢 Entregue OK"
        elif "Cancelado" in status:
            return "🔴 Recusada / Cancelada"
        return status

    df_cruzado["Situacao_Atual"] = df_cruzado["Status"].apply(definir_situacao)

    # Criando as 2 Abas principais do Painel
    aba1, aba2 = st.tabs(["📊 Acompanhamento ao Vivo (Jacsys x App)", "📈 Histórico & Gráficos de Recusa"])

    # ================= ABA 1 =================
    with aba1:
        # Filtro opcional por Transporte (Carga) ou Motorista
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            transportes = ["Todos"] + sorted(df_cruzado["Transporte"].unique().tolist())
            transp_sel = st.selectbox("🚚 Filtrar por Transporte (Romaneio):", transportes)
        with col_f2:
            motoristas = ["Todos"] + sorted(df_cruzado["Motorista"].unique().tolist())
            mot_sel = st.selectbox("👤 Filtrar por Motorista:", motoristas)

        df_aba1 = df_cruzado.copy()
        if transp_sel != "Todos":
            df_aba1 = df_aba1[df_aba1["Transporte"] == transp_sel]
        if mot_sel != "Todos":
            df_aba1 = df_aba1[df_aba1["Motorista"] == mot_sel]

        # KPIs Gerais da Carga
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

        # Resumo agrupado por Motorista
        st.subheader("🚛 Status da Rota por Motorista")
        resumo_motorista = (
            df_aba1.groupby("Motorista")
            .agg(
                Total_NFs=("NF", "count"),
                Entregues=("Situacao_Atual", lambda x: (x == "🟢 Entregue OK").sum()),
                Recusadas=("Situacao_Atual", lambda x: (x == "🔴 Recusada / Cancelada").sum()),
                Faltantes=("Situacao_Atual", lambda x: (x == "⏳ Faltante (Em Rota)").sum()),
            )
            .reset_index()
        )
        resumo_motorista["% Concluído"] = (
            (resumo_motorista["Entregues"] + resumo_motorista["Recusadas"])
            / resumo_motorista["Total_NFs"]
            * 100
        ).round(1)

        st.dataframe(resumo_motorista, use_container_width=True, hide_index=True)

        # Tabela detalhada das notas que ainda faltam entregar (ou recusadas)
        st.subheader("🔍 Detalhamento das Notas (Filtro por Situação)")
        filtro_sit = st.radio(
            "Mostrar notas:",
            ["⏳ Apenas Faltantes", "🔴 Apenas Recusadas", "🟢 Apenas Entregues", "📋 Todas"],
            horizontal=True,
        )

        df_detalhe = df_aba1.copy()
        if filtro_sit == "⏳ Apenas Faltantes":
            df_detalhe = df_detalhe[df_detalhe["Situacao_Atual"] == "⏳ Faltante (Em Rota)"]
        elif filtro_sit == "🔴 Apenas Recusadas":
            df_detalhe = df_detalhe[df_detalhe["Situacao_Atual"] == "🔴 Recusada / Cancelada"]
        elif filtro_sit == "🟢 Apenas Entregues":
            df_detalhe = df_detalhe[df_detalhe["Situacao_Atual"] == "🟢 Entregue OK"]

        colunas_exibir = ["Transporte", "Motorista", "NF", "Cliente", "Bairro", "Cidade", "Situacao_Atual", "Motivo_Real"]
        # Garante que só exibe colunas que realmente existem
        colunas_validas = [c for c in colunas_exibir if c in df_detalhe.columns]
        st.dataframe(df_detalhe[colunas_validas], use_container_width=True, hide_index=True)

         # ================= ABA 2 =================
    with aba2:
        if df_entregas.empty:
            st.warning("Aguardando os primeiros registros na aba 'Entregas'...")
        else:
            df_entregas["Motorista"] = df_entregas["Motorista"].fillna("Não informado").astype(str).str.strip()
            df_entregas["Observações"] = df_entregas["Observações"].fillna("").astype(str).str.strip()

            # Filtro rápido de data
            hoje_str = datetime.now(fuso_br).strftime("%d/%m/%Y")
            col_filtro1, col_filtro2 = st.columns([1, 3])
            with col_filtro1:
                apenas_hoje = st.toggle("📅 Filtrar apenas baixas de HOJE", value=False)

            df_filtrado = (
                df_entregas[df_entregas["Data_Hora"].astype(str).str.startswith(hoje_str)]
                if apenas_hoje
                else df_entregas
            )

            # Indicadores principais (KPIs)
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

            # Gráficos Lado a Lado
            g1, g2 = st.columns(2)

            with g1:
                st.subheader("⚠️ Motivos de Cancelamento / Recusa")
                df_recusas = df_filtrado[df_filtrado["Status"].str.contains("Cancelado")]

                if not df_recusas.empty:
                    contagem_motivos = (
                        df_recusas["Motivo_Real"].value_counts().reset_index()
                    )
                    contagem_motivos.columns = ["Motivo", "Quantidade"]

                    fig_motivos = px.bar(
                        contagem_motivos,
                        x="Quantidade",
                        y="Motivo",
                        orientation="h",
                        text="Quantidade",
                        color_discrete_sequence=["#D9381E"],
                    )
                    fig_motivos.update_layout(
                        yaxis={"categoryorder": "total ascending"},
                        xaxis_title="",
                        yaxis_title="",
                        height=360,
                        margin=dict(l=0, r=20, t=10, b=0),
                    )
                    st.plotly_chart(fig_motivos, use_container_width=True)
                else:
                    st.success("Nenhuma recusa registrada neste período!")

            with g2:
                st.subheader("🚛 Desempenho por Motorista / Placa")
                contagem_mot = (
                    df_filtrado.groupby(["Motorista", "Status"])
                    .size()
                    .reset_index(name="Qtd")
                )

                fig_mot = px.bar(
                    contagem_mot,
                    x="Motorista",
                    y="Qtd",
                    color="Status",
                    barmode="group",
                    text="Qtd",
                    color_discrete_map={
                        "🟢 Pedido Entregue OK": "#0B6E31",
                        "🔴 Cancelado / Recusado": "#D9381E",
                    },
                )
                fig_mot.update_layout(
                    xaxis_title="",
                    yaxis_title="",
                    legend_title="",
                    height=360,
                    margin=dict(l=0, r=0, t=10, b=0),
                )
                st.plotly_chart(fig_mot, use_container_width=True)

            # Tabela de últimas ocorrências críticas
            st.subheader("🚨 Últimas Notas Recusadas (Para Ação Imediata)")
            ultimas_recusas = df_filtrado[
                df_filtrado["Status"].str.contains("Cancelado")
            ].tail(10)
            if not ultimas_recusas.empty:
                st.dataframe(
                    ultimas_recusas.iloc[::-1], use_container_width=True, hide_index=True
                )
            else:
                st.info("Nenhuma ocorrência de recusa registrada até o momento.")


painel_ao_vivo()
