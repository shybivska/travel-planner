"""Точність прогнозу на відкладених даних: python -m app.forecast_report"""

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Accommodation, PriceHistory, TransportOption
from app.services.forecast import evaluate, split_by_time
from app.services.planner import load_points

NAMES = {
    "regression": "Регресія",
    "mean": "Базовий: середнє",
    "last_year": "Базовий: торік",
}


def main() -> None:
    groups = (
        ("Транспорт", TransportOption, PriceHistory.transport_option_id),
        ("Житло", Accommodation, PriceHistory.accommodation_id),
    )
    with SessionLocal() as db:
        everything = []
        for title, model, column in groups:
            results, wins = [], 0
            for item_id in db.scalars(select(model.id).order_by(model.id)):
                points = load_points(db, column, item_id)
                train, test = split_by_time(points)
                result = evaluate(points)
                results.append(result)
                best_baseline = min(
                    v["mape"] for k, v in result.items() if k != "regression"
                )
                wins += result["regression"]["mape"] < best_baseline
            everything += results
            print(f"\n{title}: {len(results)} рядів, навчання {len(train)} "
                  f"і перевірка {len(test)} записів у кожному")
            print(f"регресія точніша за обидва базові у {wins} з {len(results)}")
            show(results)
        print("\nУсього")
        show(everything)


def show(results: list[dict]) -> None:
    print("| Метод | MAE, грн | MAPE, % |")
    print("|---|---|---|")
    for key, name in NAMES.items():
        mae = sum(r[key]["mae"] for r in results) / len(results)
        mape = sum(r[key]["mape"] for r in results) / len(results)
        print(f"| {name} | {mae:.1f} | {mape:.2f} |")


if __name__ == "__main__":
    main()
