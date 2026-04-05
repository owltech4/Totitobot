import yfinance as yf
import pandas as pd


def download_stock_data(ticker: str, period: str = "6mo", interval: str = "1d") -> pd.DataFrame:
    """
    Baixa dados históricos de uma ação.
    """
    df = yf.download(ticker, period=period, interval=interval, auto_adjust=False, progress=False)

    if df is None or df.empty:
        return pd.DataFrame()

    df = df.copy()
    df.dropna(how="all", inplace=True)
    return df


def download_multiple_stocks(tickers: list[str], period: str = "6mo", interval: str = "1d") -> dict[str, pd.DataFrame]:
    """
    Baixa dados de múltiplas ações e retorna um dicionário.
    """
    result = {}

    for ticker in tickers:
        df = download_stock_data(ticker=ticker, period=period, interval=interval)
        result[ticker] = df

    return result
