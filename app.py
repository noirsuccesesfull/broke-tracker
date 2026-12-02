import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, date, timedelta
from pathlib import Path
import json
import io

from db import (
    init_db, add_bet, update_bet, delete_bet, get_bets, get_bet,
    get_stats, get_setting, set_setting
)

# Page config
st.set_page_config(
    page_title="Fonbet Tracker & Predictor",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #e31c25;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        color: #888;
        font-size: 1rem;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background: linear-gradient(135deg, #1e1e2f 0%, #2a2a40 100%);
        padding: 1rem;
        border-radius: 12px;
        border: 1px solid #333;
    }
    .positive { color: #00c853 !important; }
    .negative { color: #ff1744 !important; }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px 8px 0 0;
    }
</style>
""", unsafe_allow_html=True)

# Init
init_db()

# Sidebar navigation
st.sidebar.markdown("## 📊 Fonbet Tracker")
st.sidebar.markdown("---")

page = st.sidebar.radio(
    "Навигация",
    [
        "🏠 Dashboard",
        "📝 Мои ставки",
        "➕ Добавить ставку",
        "📈 Статистика",
        "🤖 Агент-аналитик",
        "📡 Линия Fonbet",
        "📋 Отчёт для босса",
        "⚙️ Настройки"
    ],
    label_visibility="collapsed"
)

st.sidebar.markdown("---")
st.sidebar.caption("Локальные данные • SQLite")
st.sidebar.caption("Версия 1.0")


# ==================== HELPERS ====================

SPORTS = [
    "Футбол", "Хоккей", "Баскетбол", "Теннис", "Волейбол",
    "Гандбол", "Киберспорт", "Бокс / ММА", "Настольный теннис",
    "Бейсбол", "Американский футбол", "Другое"
]

BET_TYPES = ["single", "express", "system"]
RESULTS = ["pending", "win", "lose", "void", "cashout", "half_win", "half_lose"]
RESULT_LABELS = {
    "pending": "⏳ В ожидании",
    "win": "✅ Выигрыш",
    "lose": "❌ Проигрыш",
    "void": "↩️ Возврат",
    "cashout": "💰 Кешаут",
    "half_win": "½ Выигрыш",
    "half_lose": "½ Проигрыш"
}

def format_money(val, currency="RUB"):
    if val is None:
        return "—"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:,.0f} {currency}"

def calc_profit(odds, stake, result, cashout_amount=None):
    if result == "pending":
        return 0.0
    if result == "win":
        return round(stake * (odds - 1), 2)
    if result == "lose":
        return round(-stake, 2)
    if result == "void":
        return 0.0
    if result == "cashout" and cashout_amount is not None:
        return round(cashout_amount - stake, 2)
    if result == "half_win":
        return round(stake * (odds - 1) / 2, 2)
    if result == "half_lose":
        return round(-stake / 2, 2)
    return 0.0


# ==================== PAGES ====================

def page_dashboard():
    st.markdown('<div class="main-header">Dashboard</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Обзор ставок и ключевых метрик</div>', unsafe_allow_html=True)

    # Filters
    col1, col2, col3 = st.columns(3)
    with col1:
        date_from = st.date_input("С", value=date.today() - timedelta(days=90))
    with col2:
        date_to = st.date_input("По", value=date.today())
    with col3:
        sport_filter = st.selectbox("Спорт", ["Все"] + SPORTS)

    filters = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat()
    }
    if sport_filter != "Все":
        filters["sport"] = sport_filter

    stats = get_stats(filters)
    currency = get_setting("default_currency", "RUB")

    # Metrics
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Всего ставок", stats["total_bets"])
    m2.metric("Оборот", f"{stats['total_stake']:,.0f} {currency}")
    
    profit = stats["total_profit"]
    profit_color = "normal" if profit == 0 else ("off" if profit < 0 else "normal")
    m3.metric("Прибыль / Убыток", f"{profit:+,.0f} {currency}", delta_color=profit_color)
    
    m4.metric("ROI", f"{stats['roi']:+.1f}%")
    m5.metric("Винрейт", f"{stats['winrate']:.1f}%")

    st.markdown("---")

    # Charts
    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Прибыль по месяцам")
        if stats["by_month"]:
            months = sorted(stats["by_month"].keys())
            profits = [stats["by_month"][m]["profit"] for m in months]
            fig = go.Figure(go.Bar(
                x=months,
                y=profits,
                marker_color=["#00c853" if p >= 0 else "#ff1744" for p in profits]
            ))
            fig.update_layout(
                height=320,
                margin=dict(l=20, r=20, t=30, b=20),
                yaxis_title="Прибыль",
                xaxis_title=""
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Нет данных для графика")

    with c2:
        st.subheader("Распределение по результатам")
        if stats["by_result"]:
            labels = [RESULT_LABELS.get(k, k) for k in stats["by_result"].keys()]
            values = list(stats["by_result"].values())
            fig = px.pie(names=labels, values=values, hole=0.45)
            fig.update_layout(height=320, margin=dict(l=20, r=20, t=30, b=20))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Нет данных")

    # Recent bets
    st.subheader("Последние ставки")
    recent = get_bets(limit=10, filters=filters)
    if recent:
        df = pd.DataFrame(recent)
        df_display = df[["bet_date", "sport", "event_name", "selection", "odds", "stake", "result", "profit"]].copy()
        df_display["result"] = df_display["result"].map(RESULT_LABELS)
        df_display.columns = ["Дата", "Спорт", "Событие", "Исход", "Кэф", "Сумма", "Результат", "Профит"]
        st.dataframe(df_display, use_container_width=True, hide_index=True)
    else:
        st.info("Ставок пока нет. Добавь первую на вкладке «Добавить ставку».")


def page_my_bets():
    st.markdown('<div class="main-header">Мои ставки</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Полный список с фильтрами и редактированием</div>', unsafe_allow_html=True)

    # Filters
    with st.expander("🔍 Фильтры", expanded=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            f_result = st.selectbox("Результат", ["Все"] + list(RESULT_LABELS.keys()), format_func=lambda x: RESULT_LABELS.get(x, x))
        with c2:
            f_sport = st.selectbox("Спорт", ["Все"] + SPORTS)
        with c3:
            f_type = st.selectbox("Тип", ["Все"] + BET_TYPES)
        with c4:
            f_search = st.text_input("Поиск", placeholder="событие, исход, тег...")

        c5, c6 = st.columns(2)
        with c5:
            f_from = st.date_input("Дата с", value=None)
        with c6:
            f_to = st.date_input("Дата по", value=None)

    filters = {}
    if f_result != "Все":
        filters["result"] = f_result
    if f_sport != "Все":
        filters["sport"] = f_sport
    if f_type != "Все":
        filters["bet_type"] = f_type
    if f_search:
        filters["search"] = f_search
    if f_from:
        filters["date_from"] = f_from.isoformat()
    if f_to:
        filters["date_to"] = f_to.isoformat()

    bets = get_bets(limit=500, filters=filters)

    st.write(f"**Найдено:** {len(bets)} ставок")

    if not bets:
        st.info("Нет ставок по выбранным фильтрам.")
        return

    # Table with actions
    for bet in bets:
        with st.container():
            cols = st.columns([1.2, 1, 2.5, 1.5, 0.8, 0.9, 1, 1.2])
            cols[0].write(bet["bet_date"][:10] if bet["bet_date"] else "—")
            cols[1].write(bet.get("sport") or "—")
            cols[2].write(f"**{bet['event_name']}**")
            cols[3].write(bet.get("selection") or "—")
            cols[4].write(f"{bet['odds']:.2f}")
            cols[5].write(f"{bet['stake']:.0f}")
            cols[6].write(RESULT_LABELS.get(bet["result"], bet["result"]))
            profit = bet.get("profit") or 0
            color = "🟢" if profit > 0 else ("🔴" if profit < 0 else "⚪")
            cols[7].write(f"{color} {profit:+.0f}")

            # Expand for details + edit
            with st.expander("Подробнее / Редактировать", expanded=False):
                edit_bet_form(bet)

            st.divider()


def edit_bet_form(bet: dict):
    with st.form(key=f"edit_{bet['id']}"):
        c1, c2, c3 = st.columns(3)
        with c1:
            bet_date = st.date_input("Дата ставки", value=date.fromisoformat(bet["bet_date"][:10]) if bet.get("bet_date") else date.today())
            sport = st.selectbox("Спорт", SPORTS, index=SPORTS.index(bet["sport"]) if bet.get("sport") in SPORTS else 0)
            league = st.text_input("Лига / Турнир", value=bet.get("league") or "")
        with c2:
            event_name = st.text_input("Событие *", value=bet.get("event_name") or "")
            market = st.text_input("Рынок", value=bet.get("market") or "")
            selection = st.text_input("Исход / Выбор", value=bet.get("selection") or "")
        with c3:
            odds = st.number_input("Коэффициент", min_value=1.01, value=float(bet.get("odds") or 1.5), step=0.01, format="%.2f")
            stake = st.number_input("Сумма ставки", min_value=1.0, value=float(bet.get("stake") or 100), step=10.0)
            currency = st.selectbox("Валюта", ["RUB", "USD", "EUR", "KZT"], index=["RUB", "USD", "EUR", "KZT"].index(bet.get("currency") or "RUB"))

        c4, c5, c6 = st.columns(3)
        with c4:
            bet_type = st.selectbox("Тип ставки", BET_TYPES, index=BET_TYPES.index(bet.get("bet_type") or "single"))
            result = st.selectbox("Результат", RESULTS, index=RESULTS.index(bet.get("result") or "pending"), format_func=lambda x: RESULT_LABELS.get(x, x))
        with c5:
            is_live = st.checkbox("Live-ставка", value=bool(bet.get("is_live")))
            cashout_amount = st.number_input("Сумма кешаута (если был)", min_value=0.0, value=float(bet.get("cashout_amount") or 0), step=10.0)
        with c6:
            tags_str = st.text_input("Теги (через запятую)", value=", ".join(bet.get("tags") or []))
            bookmaker = st.text_input("Букмекер", value=bet.get("bookmaker") or "Fonbet")

        comment = st.text_area("Комментарий", value=bet.get("comment") or "", height=80)
        notes = st.text_area("Заметки (внутренние)", value=bet.get("notes") or "", height=60)

        col_save, col_del, _ = st.columns([1, 1, 4])
        submitted = col_save.form_submit_button("💾 Сохранить", type="primary")
        delete_clicked = col_del.form_submit_button("🗑️ Удалить", type="secondary")

        if submitted:
            tags = [t.strip() for t in tags_str.split(",") if t.strip()]
            profit = calc_profit(odds, stake, result, cashout_amount if result == "cashout" else None)
            update_bet(bet["id"], {
                "bet_date": bet_date.isoformat(),
                "sport": sport,
                "league": league,
                "event_name": event_name,
                "market": market,
                "selection": selection,
                "odds": odds,
                "stake": stake,
                "currency": currency,
                "bet_type": bet_type,
                "result": result,
                "profit": profit,
                "cashout_amount": cashout_amount if result == "cashout" else None,
                "tags": tags,
                "comment": comment,
                "bookmaker": bookmaker,
                "is_live": is_live,
                "notes": notes
            })
            st.success("Ставка обновлена!")
            st.rerun()

        if delete_clicked:
            delete_bet(bet["id"])
            st.success("Ставка удалена")
            st.rerun()


def page_add_bet():
    st.markdown('<div class="main-header">Добавить ставку</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Максимально подробная форма</div>', unsafe_allow_html=True)

    with st.form("add_bet_form", clear_on_submit=True):
        st.subheader("Основное")
        c1, c2, c3 = st.columns(3)
        with c1:
            bet_date = st.date_input("Дата ставки *", value=date.today())
            sport = st.selectbox("Спорт *", SPORTS)
            league = st.text_input("Лига / Турнир")
        with c2:
            event_name = st.text_input("Событие *", placeholder="Команда А — Команда Б")
            market = st.text_input("Рынок", placeholder="Исход матча, Тотал, Фора...")
            selection = st.text_input("Исход / Выбор *", placeholder="П1, Больше 2.5, Фора -1.5")
        with c3:
            odds = st.number_input("Коэффициент *", min_value=1.01, value=1.85, step=0.01, format="%.2f")
            stake = st.number_input("Сумма ставки *", min_value=1.0, value=1000.0, step=100.0)
            currency = st.selectbox("Валюта", ["RUB", "USD", "EUR", "KZT"])

        st.subheader("Тип и результат")
        c4, c5, c6 = st.columns(3)
        with c4:
            bet_type = st.selectbox("Тип ставки", BET_TYPES, format_func=lambda x: {"single": "Ординар", "express": "Экспресс", "system": "Система"}[x])
            is_live = st.checkbox("Live-ставка")
        with c5:
            result = st.selectbox("Результат", RESULTS, format_func=lambda x: RESULT_LABELS.get(x, x))
            cashout_amount = st.number_input("Сумма кешаута (если применимо)", min_value=0.0, value=0.0, step=50.0)
        with c6:
            bookmaker = st.text_input("Букмекер", value="Fonbet")
            tags_str = st.text_input("Теги (через запятую)", placeholder="value, live, high-odds")

        st.subheader("Комментарии")
        comment = st.text_area("Комментарий к ставке", height=100, placeholder="Почему поставил, источники информации...")
        notes = st.text_area("Внутренние заметки", height=70, placeholder="Только для себя")

        submitted = st.form_submit_button("➕ Добавить ставку", type="primary", use_container_width=True)

        if submitted:
            if not event_name or not selection:
                st.error("Заполни обязательные поля: Событие и Исход")
            else:
                tags = [t.strip() for t in tags_str.split(",") if t.strip()]
                profit = calc_profit(odds, stake, result, cashout_amount if result == "cashout" else None)
                bet_id = add_bet({
                    "bet_date": bet_date.isoformat(),
                    "sport": sport,
                    "league": league,
                    "event_name": event_name,
                    "market": market,
                    "selection": selection,
                    "odds": odds,
                    "stake": stake,
                    "currency": currency,
                    "bet_type": bet_type,
                    "result": result,
                    "profit": profit,
                    "cashout_amount": cashout_amount if result == "cashout" else None,
                    "tags": tags,
                    "comment": comment,
                    "bookmaker": bookmaker,
                    "is_live": is_live,
                    "notes": notes
                })
                st.success(f"✅ Ставка #{bet_id} успешно добавлена! Профит: {profit:+.0f}")


def page_statistics():
    st.markdown('<div class="main-header">Статистика</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Глубокая аналитика по ставкам</div>', unsafe_allow_html=True)

    filters = {}
    with st.expander("Фильтры периода", expanded=False):
        c1, c2 = st.columns(2)
        with c1:
            date_from = st.date_input("С", value=date.today() - timedelta(days=180), key="stat_from")
        with c2:
            date_to = st.date_input("По", value=date.today(), key="stat_to")
        filters["date_from"] = date_from.isoformat()
        filters["date_to"] = date_to.isoformat()

    stats = get_stats(filters)
    currency = get_setting("default_currency", "RUB")

    if stats["total_bets"] == 0:
        st.warning("Нет данных за выбранный период.")
        return

    # Key metrics
    st.subheader("Ключевые показатели")
    cols = st.columns(6)
    cols[0].metric("Ставок", stats["total_bets"])
    cols[1].metric("Оборот", f"{stats['total_stake']:,.0f}")
    cols[2].metric("P&L", f"{stats['total_profit']:+,.0f}")
    cols[3].metric("ROI", f"{stats['roi']:+.1f}%")
    cols[4].metric("Винрейт", f"{stats['winrate']:.1f}%")
    cols[5].metric("Средний кэф", f"{stats['avg_odds']:.2f}")

    st.markdown("---")

    # By sport
    st.subheader("По видам спорта")
    if stats["by_sport"]:
        sport_data = []
        for sport, data in stats["by_sport"].items():
            roi = (data["profit"] / data["stake"] * 100) if data["stake"] else 0
            sport_data.append({
                "Спорт": sport,
                "Ставок": data["count"],
                "Оборот": data["stake"],
                "Прибыль": data["profit"],
                "ROI %": round(roi, 1)
            })
        df_sport = pd.DataFrame(sport_data).sort_values("Прибыль", ascending=False)
        st.dataframe(df_sport, use_container_width=True, hide_index=True)

        fig = px.bar(df_sport, x="Спорт", y="Прибыль", color="Прибыль",
                     color_continuous_scale=["#ff1744", "#888", "#00c853"])
        fig.update_layout(height=350, margin=dict(t=20))
        st.plotly_chart(fig, use_container_width=True)

    # Monthly trend
    st.subheader("Динамика по месяцам")
    if stats["by_month"]:
        months = sorted(stats["by_month"].keys())
        df_month = pd.DataFrame([
            {
                "Месяц": m,
                "Ставок": stats["by_month"][m]["count"],
                "Оборот": stats["by_month"][m]["stake"],
                "Прибыль": stats["by_month"][m]["profit"]
            } for m in months
        ])
        fig = go.Figure()
        fig.add_trace(go.Bar(name="Прибыль", x=df_month["Месяц"], y=df_month["Прибыль"],
                             marker_color=["#00c853" if p >= 0 else "#ff1744" for p in df_month["Прибыль"]]))
        fig.add_trace(go.Scatter(name="Оборот", x=df_month["Месяц"], y=df_month["Оборот"],
                                 yaxis="y2", mode="lines+markers", line=dict(color="#2196f3")))
        fig.update_layout(
            height=400,
            yaxis=dict(title="Прибыль"),
            yaxis2=dict(title="Оборот", overlaying="y", side="right"),
            legend=dict(orientation="h")
        )
        st.plotly_chart(fig, use_container_width=True)


def page_agent():
    st.markdown('<div class="main-header">Агент-аналитик</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Анализ портфеля + рекомендации</div>', unsafe_allow_html=True)

    stats = get_stats()
    bets = get_bets(limit=5000)

    if not bets:
        st.info("Добавь ставки, чтобы агент мог провести анализ.")
        return

    # Analysis
    st.subheader("📊 Анализ текущего портфеля")

    settled = [b for b in bets if b["result"] not in ("pending", None)]
    pending = [b for b in bets if b["result"] == "pending"]

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Рассчитано", len(settled))
        st.metric("В игре", len(pending))
    with col2:
        avg_stake = sum(b["stake"] for b in bets) / len(bets)
        st.metric("Средняя ставка", f"{avg_stake:,.0f}")
        high_odds = [b for b in bets if (b.get("odds") or 0) >= 3.0]
        st.metric("Ставок с кэфом ≥ 3.0", len(high_odds))
    with col3:
        live_bets = [b for b in bets if b.get("is_live")]
        st.metric("Live-ставок", len(live_bets))
        express = [b for b in bets if b.get("bet_type") == "express"]
        st.metric("Экспрессов", len(express))

    st.markdown("---")

    # Recommendations
    st.subheader("🤖 Рекомендации агента")

    recommendations = []

    if stats["roi"] < -10:
        recommendations.append({
            "level": "critical",
            "title": "Отрицательный ROI",
            "text": f"Текущий ROI {stats['roi']:.1f}%. Рекомендуется пересмотреть стратегию, уменьшить средний размер ставки и сосредоточиться на рынках с лучшей исторической результативностью."
        })
    elif stats["roi"] > 8:
        recommendations.append({
            "level": "good",
            "title": "Хороший ROI",
            "text": f"ROI {stats['roi']:.1f}% — сильный результат. Продолжай в том же духе, но не увеличивай резко размер ставок."
        })

    if stats["winrate"] < 40 and stats["settled_count"] > 20:
        recommendations.append({
            "level": "warning",
            "title": "Низкий винрейт",
            "text": f"Винрейт {stats['winrate']:.1f}%. Возможно, стоит снизить средние коэффициенты или улучшить отбор событий."
        })

    # Best / worst sports
    if stats["by_sport"]:
        sorted_sports = sorted(stats["by_sport"].items(), key=lambda x: x[1]["profit"], reverse=True)
        best = sorted_sports[0]
        worst = sorted_sports[-1]
        if best[1]["profit"] > 0:
            recommendations.append({
                "level": "good",
                "title": f"Лучший спорт: {best[0]}",
                "text": f"Прибыль {best[1]['profit']:+.0f} при {best[1]['count']} ставках. Имеет смысл увеличить фокус на этом виде спорта."
            })
        if worst[1]["profit"] < -500 and worst[0] != best[0]:
            recommendations.append({
                "level": "warning",
                "title": f"Проблемный спорт: {worst[0]}",
                "text": f"Убыток {worst[1]['profit']:+.0f}. Рекомендуется временно сократить или исключить ставки на этот спорт."
            })

    # High variance warning
    if any((b.get("odds") or 0) > 5 for b in bets[-30:]):
        recommendations.append({
            "level": "info",
            "title": "Высокие коэффициенты",
            "text": "В последних ставках встречаются кэфы > 5.0. Это повышает дисперсию. Убедись, что размер таких ставок соответствует банкроллу."
        })

    if not recommendations:
        recommendations.append({
            "level": "info",
            "title": "Стабильная картина",
            "text": "Явных красных флагов не обнаружено. Продолжай вести статистику и периодически пересматривай результаты."
        })

    for rec in recommendations:
        if rec["level"] == "critical":
            st.error(f"**{rec['title']}**\n\n{rec['text']}")
        elif rec["level"] == "warning":
            st.warning(f"**{rec['title']}**\n\n{rec['text']}")
        elif rec["level"] == "good":
            st.success(f"**{rec['title']}**\n\n{rec['text']}")
        else:
            st.info(f"**{rec['title']}**\n\n{rec['text']}")

    st.markdown("---")
    st.subheader("Простой прогнозный блок")
    st.caption("На основе исторической статистики (не является финансовым советом)")

    # Simple expected value by sport
    if stats["by_sport"]:
        st.write("**Ожидаемая ценность по спортам (на основе прошлых ROI):**")
        for sport, data in sorted(stats["by_sport"].items(), key=lambda x: x[1]["profit"], reverse=True):
            roi = (data["profit"] / data["stake"] * 100) if data["stake"] else 0
            bar = "█" * max(0, min(20, int(abs(roi) / 2)))
            color = "green" if roi >= 0 else "red"
            st.markdown(f"- **{sport}**: ROI `{roi:+.1f}%`  {bar}")


def page_line():
    st.markdown('<div class="main-header">Линия Fonbet</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Публичные коэффициенты (экспериментально)</div>', unsafe_allow_html=True)

    st.warning("""
    **Важно:**  
    Fonbet не предоставляет стабильный публичный API.  
    Данные берутся из открытых эндпоинтов линии и могут перестать работать в любой момент.  
    Используй только для ознакомления. Для серьёзной работы лучше подключить платный odds-фид.
    """)

    st.info("Функция в разработке. В следующей версии добавлю рабочий парсер публичной линии + сохранение снимков.")

    # Placeholder for future
    with st.expander("Как это будет работать"):
        st.markdown("""
        1. Запрос к публичным эндпоинтам линии Fonbet (listBase / event)
        2. Парсинг событий, рынков и коэффициентов
        3. Сохранение снимков в локальную БД
        4. Сравнение с твоими ставками (value detection)
        5. Уведомления при сильном движении линии
        """)

    st.subheader("Временный ручной ввод линии")
    st.caption("Пока можно вручную фиксировать интересные коэффициенты")

    with st.form("manual_line"):
        c1, c2 = st.columns(2)
        with c1:
            event = st.text_input("Событие")
            market = st.text_input("Рынок")
        with c2:
            selection = st.text_input("Исход")
            odds = st.number_input("Коэффициент", min_value=1.01, value=1.90, step=0.01)
        note = st.text_input("Заметка")
        if st.form_submit_button("Сохранить в заметки"):
            st.success("Сохранено (в будущем — в таблицу снимков линии)")


def page_report():
    st.markdown('<div class="main-header">Отчёт для босса</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Генерация красивых отчётов</div>', unsafe_allow_html=True)

    boss_name = get_setting("boss_name", "Босс")
    report_title = get_setting("report_title", "Отчёт по ставкам Fonbet")
    company = get_setting("company_name", "")

    with st.form("report_form"):
        c1, c2 = st.columns(2)
        with c1:
            date_from = st.date_input("Период с", value=date.today().replace(day=1))
            title = st.text_input("Заголовок отчёта", value=report_title)
        with c2:
            date_to = st.date_input("Период по", value=date.today())
            recipient = st.text_input("Кому", value=boss_name)

        include_details = st.checkbox("Включить детальный список ставок", value=True)
        include_charts_note = st.checkbox("Добавить текстовое описание графиков", value=True)

        generate = st.form_submit_button("📄 Сформировать отчёт", type="primary")

    if generate:
        filters = {
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat()
        }
        stats = get_stats(filters)
        bets = get_bets(limit=5000, filters=filters)
        currency = get_setting("default_currency", "RUB")

        st.success("Отчёт готов")

        # Summary
        st.subheader(title)
        st.write(f"**Период:** {date_from.strftime('%d.%m.%Y')} — {date_to.strftime('%d.%m.%Y')}")
        st.write(f"**Получатель:** {recipient}")
        if company:
            st.write(f"**Компания:** {company}")

        st.markdown("---")
        st.markdown("### Сводка")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Количество ставок", stats["total_bets"])
        col2.metric("Общий оборот", f"{stats['total_stake']:,.0f} {currency}")
        col3.metric("Прибыль / Убыток", f"{stats['total_profit']:+,.0f} {currency}")
        col4.metric("ROI", f"{stats['roi']:+.1f}%")

        st.markdown(f"""
        - **Винрейт:** {stats['winrate']:.1f}%  
        - **Средний коэффициент:** {stats['avg_odds']:.2f}  
        - **Выигрышей:** {stats['wins']} | **Проигрышей:** {stats['losses']} | **В ожидании:** {stats['pending']}
        """)

        if stats["by_sport"]:
            st.markdown("### По видам спорта")
            sport_rows = []
            for sport, data in sorted(stats["by_sport"].items(), key=lambda x: x[1]["profit"], reverse=True):
                roi = (data["profit"] / data["stake"] * 100) if data["stake"] else 0
                sport_rows.append({
                    "Спорт": sport,
                    "Ставок": data["count"],
                    "Оборот": round(data["stake"]),
                    "P&L": round(data["profit"]),
                    "ROI %": round(roi, 1)
                })
            st.dataframe(pd.DataFrame(sport_rows), use_container_width=True, hide_index=True)

        if include_details and bets:
            st.markdown("### Детальный список ставок")
            df = pd.DataFrame(bets)
            cols_show = ["bet_date", "sport", "event_name", "selection", "odds", "stake", "result", "profit", "comment"]
            df_show = df[[c for c in cols_show if c in df.columns]].copy()
            df_show["result"] = df_show["result"].map(RESULT_LABELS)
            df_show.columns = ["Дата", "Спорт", "Событие", "Исход", "Кэф", "Сумма", "Результат", "Профит", "Комментарий"]
            st.dataframe(df_show, use_container_width=True, hide_index=True)

        # Export buttons
        st.markdown("---")
        st.subheader("Экспорт")

        # Excel
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            # Summary sheet
            summary_df = pd.DataFrame([
                ["Период", f"{date_from} — {date_to}"],
                ["Всего ставок", stats["total_bets"]],
                ["Оборот", stats["total_stake"]],
                ["Прибыль", stats["total_profit"]],
                ["ROI %", round(stats["roi"], 2)],
                ["Винрейт %", round(stats["winrate"], 2)],
                ["Средний кэф", round(stats["avg_odds"], 2)],
            ], columns=["Показатель", "Значение"])
            summary_df.to_excel(writer, sheet_name="Сводка", index=False)

            if stats["by_sport"]:
                pd.DataFrame(sport_rows).to_excel(writer, sheet_name="По спортам", index=False)

            if bets:
                export_df = pd.DataFrame(bets)
                export_df.to_excel(writer, sheet_name="Ставки", index=False)

        st.download_button(
            label="📥 Скачать Excel-отчёт",
            data=output.getvalue(),
            file_name=f"fonbet_report_{date_from}_{date_to}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )


def page_settings():
    st.markdown('<div class="main-header">Настройки</div>', unsafe_allow_html=True)

    with st.form("settings_form"):
        boss_name = st.text_input("Имя босса (для отчётов)", value=get_setting("boss_name", "Босс"))
        report_title = st.text_input("Заголовок отчёта по умолчанию", value=get_setting("report_title", "Отчёт по ставкам Fonbet"))
        company = st.text_input("Название компании / отдела", value=get_setting("company_name", ""))
        currency = st.selectbox("Валюта по умолчанию", ["RUB", "USD", "EUR", "KZT"],
                                index=["RUB", "USD", "EUR", "KZT"].index(get_setting("default_currency", "RUB")))

        if st.form_submit_button("Сохранить настройки"):
            set_setting("boss_name", boss_name)
            set_setting("report_title", report_title)
            set_setting("company_name", company)
            set_setting("default_currency", currency)
            st.success("Настройки сохранены")

    st.markdown("---")
    st.subheader("База данных")
    st.write(f"Путь: `{Path('fonbet_tracker.db').absolute()}`")
    if st.button("Пересоздать таблицы (осторожно!)"):
        init_db()
        st.warning("Таблицы пересозданы (данные сохранились, если структура не менялась)")


# ==================== ROUTER ====================

if page == "🏠 Dashboard":
    page_dashboard()
elif page == "📝 Мои ставки":
    page_my_bets()
elif page == "➕ Добавить ставку":
    page_add_bet()
elif page == "📈 Статистика":
    page_statistics()
elif page == "🤖 Агент-аналитик":
    page_agent()
elif page == "📡 Линия Fonbet":
    page_line()
elif page == "📋 Отчёт для босса":
    page_report()
elif page == "⚙️ Настройки":
    page_settings()
