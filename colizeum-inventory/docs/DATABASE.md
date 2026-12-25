# База данных

```mermaid
erDiagram
    clubs ||--o{ users : ""
    clubs ||--o{ categories : ""
    clubs ||--o{ suppliers : ""
    clubs ||--o{ products : ""
    clubs ||--o{ attachments : ""
    clubs ||--o{ audit_logs : ""
    categories |o--o{ products : ""
    clubs ||--o{ inventory_sessions : ""
    inventory_sessions ||--|{ inventory_items : ""
    products ||--o{ inventory_items : ""
    suppliers |o--o{ stock_receipts : ""
    stock_receipts ||--|{ stock_receipt_items : ""
    products ||--o{ stock_receipt_items : ""
    products ||--o{ stock_writeoffs : ""
    products ||--o{ stock_movements : ""
    stock_receipts |o--o{ stock_movements : ""
    stock_writeoffs |o--o{ stock_movements : ""
    inventory_sessions |o--o{ stock_movements : ""

    products {
        numeric current_stock "расчётный остаток"
        numeric last_actual_qty "подтверждён пересчётом"
        timestamptz last_actual_at
        numeric purchase_price
    }
    inventory_items {
        numeric expected_qty "снимок на старте"
        numeric base_qty "расчёт на момент пересчёта"
        numeric actual_qty "факт"
        numeric unit_cost "снимок цены"
    }
    stock_movements {
        text type "initial receipt sale writeoff adjustment inventory reversal"
        numeric quantity "со знаком"
        numeric balance_after
        text source "manual import ocr text inventory"
        text op_key "защита от повтора"
    }
```

Служебная таблица `fsm_states` хранит состояние диалогов: перезапуск бота не теряет ввод.

## Гарантии на уровне базы

- **Изоляция клубов**: составные внешние ключи `(club_id, product_id)` не дают операции сослаться на товар другого клуба.
- **Неизменяемая история**: триггеры запрещают `UPDATE`/`DELETE` в `stock_movements` и `audit_logs` и `DELETE` в
  поступлениях, списаниях и инвентаризациях.
- **Одна активная инвентаризация** на клуб: частичный уникальный индекс.
- **Однократность**: уникальный `op_key` операции.
- **Параллельная работа**: строки товаров блокируются `FOR UPDATE` в порядке `id`.

## Правила учёта

`current_stock` всегда равен сумме `stock_movements.quantity`. Сверка: Настройки → 🔎 Проверка учёта.

**Разница = факт − расчётный остаток на момент пересчёта позиции** (`base_qty`). Если операций после старта не было, он
равен снимку (`expected_qty`). Зачем отдельное поле: товар, принятый после старта, но до пересчёта, уже стоит на полке, и
сравнение с голым снимком показало бы ложный излишек. После пересчёта позиции:

| Операция | Влияние на результат проверки |
|---|---|
| Поступление, списание | нет — прибавятся к подтверждённому остатку |
| Продажи, корректировки | сдвигают `base_qty`: относятся к периоду до пересчёта |

Оба значения есть в Excel-отчёте. Стоимость считается по закупочной цене, зафиксированной на старте. Запас оценивается по
последней закупочной цене.
