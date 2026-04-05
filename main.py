from datetime import datetime

from config import (
    STOCKS,
    PERIOD,
    INTERVAL,
    TOP_N,
    RANKING_OUTPUT_DIR,
    CHART_OUTPUT_DIR,
)
from src.data_loader import download_multiple_stocks
from src.indicators import add_indicators
from src.strategy import analyze_stock
from src.ranking import build_ranking
from src.report import save_ranking_csv, save_ranking_excel, plot_ranking_scores
from src.utils import ensure_directories


def main():
    ensure_directories()

    print("Baixando dados...")
    stock_data = download_multiple_stocks(
        tickers=STOCKS,
        period=PERIOD,
        interval=INTERVAL,
    )

    print("Calculando indicadores e score...")
    analyses = []

    for ticker, df in stock_data.items():
        if df.empty:
            print(f"[AVISO] Sem dados para {ticker}")
            continue

        df = add_indicators(df)
        result = analyze_stock(ticker=ticker, df=df)

        if result is not None:
            analyses.append(result)

    if not analyses:
        print("Nenhuma análise foi gerada.")
        return

    ranking_df = build_ranking(analyses=analyses, top_n=TOP_N)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = f"{RANKING_OUTPUT_DIR}/ranking_{timestamp}.csv"
    excel_path = f"{RANKING_OUTPUT_DIR}/ranking_{timestamp}.xlsx"
    chart_path = f"{CHART_OUTPUT_DIR}/ranking_scores_{timestamp}.png"

    save_ranking_csv(ranking_df, csv_path)
    save_ranking_excel(ranking_df, excel_path)
    plot_ranking_scores(ranking_df, chart_path)

    print("\nRanking final:")
    print(ranking_df.to_string(index=False))

    print(f"\nCSV salvo em: {csv_path}")
    print(f"Excel salvo em: {excel_path}")
    print(f"Gráfico salvo em: {chart_path}")


if __name__ == "__main__":
    main()
    