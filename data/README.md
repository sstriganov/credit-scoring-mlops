# Данные

I-Cheng Yeh (2009). [Default of Credit Card Clients](https://doi.org/10.24432/C55S3H). UCI Machine Learning Repository. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Файл credit.csv соответствует UCI_Credit_Card.csv из [архива Kaggle](https://www.kaggle.com/datasets/uciml/default-of-credit-card-clients-dataset). SHA-256 исходной таблицы `a0f0ab49d6326671d6cd83be5c88dcf18007025fe9a53ecd699119c871176ca1`.

В таблице 30 000 клиентов. Цель default.payment.next.month равна 1 при дефолте в следующем месяце. Колонки PAY_0, PAY_2, ..., PAY_6 хранят статус платежей с сентября по апрель 2005 года. BILL_AMT1..6 и PAY_AMT1..6 относятся к тем же месяцам и указаны в целых NT$. Столбец LIMIT_BAL задаёт лимит карты.

В обучение попадают только эти 19 признаков и семь производных. ID, возраст, пол, образование и семейное положение исключаются. Для развёртывания используются только веса сети и функция расчёта признаков. В образе API нет клиентской таблицы.
