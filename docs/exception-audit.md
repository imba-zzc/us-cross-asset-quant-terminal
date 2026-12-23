# 后端异常处理审计

行号基于修改前的 `cf8a872`，路径相对 `backend/app/`。每行对应一个原始宽泛捕获。优先将有误导性默认结果的分支归为 c。

共 124 处。a 为 38 处边界兜底，b 为 72 处收窄或删除，c 为 14 处缺失语义修复。a 类仅记录异常类型，诊断码由业务结果、进度、命令行输出或提供方诊断返回。b 类不再捕获未列明的程序错误。

| 文件:行号 | 原行为 | 处理方式 |
|---|---|---|
| `analytics/delta.py:22` | `calculate_delta` 返回缺失 | **b** 收窄到 `(ArithmeticError, ValueError, TypeError)` |
| `analytics/market_calendar.py:9` | `market_calendar` 缺时区库时假定 UTC−5 | **c** 返回 None 并阻止错误时区启动，eastern_zone_unavailable |
| `analytics/positioning_engine.py:732` | `build_cftc_contract_card` 日期反复转换，异常时保留未过期 | **b** 直接用已校验的 date 计算，删除捕获 |
| `config.py:361` | `load_configs` 记录异常并继续 | **b** 收窄到 `(OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError)` |
| `config.py:383` | `load_configs` 记录异常并继续 | **b** 收窄到 `(OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError)` |
| `config.py:462` | `load_configs` 记录异常并向上抛出 | **b** 收窄到 `(OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError)` |
| `config.py:472` | `load_configs` 记录异常并继续 | **b** 收窄到 `(OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError)` |
| `config.py:480` | `load_configs` 记录异常并继续 | **b** 收窄到 `(OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError)` |
| `config.py:488` | `load_configs` 记录异常并继续 | **b** 收窄到 `(OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError)` |
| `db/cds_repository.py:57` | `db_to_cds_obs` 记录异常并继续 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `db/cds_repository.py:65` | `db_to_cds_obs` 记录异常并继续 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `db/database.py:26` | `_set_sqlite_pragmas` 记录异常并继续 | **b** 收窄到 `sqlite3.Error` |
| `db/database.py:94` | `init_db` 记录异常并返回失败状态 | **b** 收窄到 `SQLAlchemyError` |
| `db/liquidity_repository.py:93` | `_row_to_point` 损坏的元数据替换为空字典 | **c** 元数据标记 unreadable_liquidity_metadata，保留独立观测值 |
| `db/positioning_repository.py:179` | `get_latest_cta_reference_snapshot` 返回缺失 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `db/repository.py:137` | `db_to_record` 记录异常并继续 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `db/repository.py:144` | `db_to_record` 记录异常并继续 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/dtcc_cds.py:119` | `_download_zip` 跳过 | **b** 收窄到 `OSError` |
| `providers/dtcc_cds.py:133` | `_download_zip` 跳过 | **b** 收窄到 `OSError` |
| `providers/dtcc_cds.py:142` | `_download_zip` 跳过 | **b** 收窄到 `OSError` |
| `providers/dtcc_cds.py:146` | `_download_zip` 记录异常并跳过 | **b** 收窄到 `(OSError, ValueError, HTTPException)` |
| `providers/dtcc_cds.py:154` | `_download_zip` 跳过 | **b** 收窄到 `OSError` |
| `providers/dtcc_cds.py:168` | `_iter_csv_rows_from_zip` 记录异常并返回失败状态 | **b** 收窄到 `(OSError, zipfile.BadZipFile, csv.Error, ValueError, KeyError, RuntimeError)` |
| `providers/dtcc_cds.py:203` | `_get_risk_free_rate` 国债查询异常后代入固定利率 | **c** 利率和依赖估值为 None，保留直接报价，missing_cds_rate |
| `providers/index_valuation.py:583` | `_read_cache_bytes` 返回缺失 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/index_valuation.py:594` | `_read_stale_cache_bytes` 返回缺失 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/index_valuation.py:605` | `_write_cache_bytes` 记录异常并继续 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/index_valuation.py:635` | `_http_get_cached` 重试或读缓存 | **b** 收窄到 `(httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)` |
| `providers/index_valuation.py:674` | `fetch_sec_ticker_map` 返回失败状态 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/index_valuation.py:751` | `fetch_company_fundamentals_cached` 跳过 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/index_valuation.py:767` | `fetch_company_fundamentals_cached` 重试或读缓存 | **b** 收窄到 `(httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)` |
| `providers/index_valuation.py:776` | `fetch_company_fundamentals_cached` 跳过 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/index_valuation.py:795` | `fetch_price_history_cached` 跳过 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/index_valuation.py:816` | `fetch_price_history_cached` 重试或读缓存 | **b** 收窄到 `(httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)` |
| `providers/index_valuation.py:825` | `fetch_price_history_cached` 跳过 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/index_valuation.py:969` | `fetch_full_universe_bundle` 记录异常并返回失败状态 | **a** 边界保留，报告 `valuation_worker_failed` |
| `providers/macro_liquidity.py:144` | `_read_cache` 返回缺失 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/macro_liquidity.py:155` | `_read_stale_cache` 返回缺失 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/macro_liquidity.py:164` | `_write_cache` 记录异常并继续 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/macro_liquidity.py:191` | `_fetch_text` 重试或读缓存 | **b** 收窄到 `(httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)` |
| `providers/macro_liquidity.py:324` | `parse_nyfed_srf_json` 返回空结果 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/macro_liquidity.py:407` | `parse_nyfed_pd_json` 返回空结果 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/macro_liquidity.py:564` | `parse_yahoo_move_json` 返回空结果 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/macro_liquidity.py:576` | `parse_yahoo_move_json` 继续处理 | **b** 收窄到 `(ValueError, TypeError, OSError, OverflowError)` |
| `providers/macro_liquidity.py:610` | `parse_nyfed_sofr_dist_json` 返回空结果 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/macro_liquidity.py:817` | `fetch_all_raw_series` 记录异常并继续 | **a** 边界保留，报告 `liquidity_fetch_failed` |
| `providers/positioning.py:70` | `_safe_int` 返回缺失 | **b** 收窄到 `(ValueError, TypeError, OverflowError)` |
| `providers/positioning.py:98` | `parse_simplify_cta_xlsx` 记录异常并返回缺失 | **b** 收窄到 `(OSError, zipfile.BadZipFile, ET.ParseError, KeyError, ValueError)` |
| `providers/positioning.py:109` | `parse_simplify_cta_xlsx` 共享字符串损坏后假定为空 | **c** 工作簿不可用，invalid_cta_workbook |
| `providers/positioning.py:150` | `parse_simplify_cta_xlsx` 关系损坏时猜测工作表路径 | **c** 工作簿不可用，invalid_cta_workbook |
| `providers/positioning.py:318` | `_read_cache_text` 返回缺失 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/positioning.py:329` | `_read_stale_cache_text` 返回缺失 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/positioning.py:338` | `_write_cache_text` 记录异常并继续 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/positioning.py:350` | `_read_cache_bytes` 返回缺失 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/positioning.py:359` | `_write_cache_bytes` 记录异常并继续 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/positioning.py:395` | `fetch_cftc_history` 记录异常并返回失败状态 | **b** 收窄到 `(httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)` |
| `providers/positioning.py:407` | `fetch_cftc_history` 继续处理 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/positioning.py:625` | `fetch_yahoo_history` 记录异常并返回缺失 | **b** 收窄到 `(httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)` |
| `providers/positioning.py:634` | `fetch_yahoo_history` 记录异常并返回缺失 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/positioning.py:683` | `fetch_yahoo_history` 返回缺失 | **b** 收窄到 `(ValueError, TypeError, OSError, OverflowError)` |
| `providers/positioning.py:746` | `fetch_all_market_histories` 返回失败状态 | **a** 边界保留，报告 `yahoo_worker_failed` |
| `providers/positioning.py:769` | `fetch_simplify_cta_book` 返回缺失 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `providers/positioning.py:790` | `fetch_simplify_cta_book` 记录异常并返回缺失 | **b** 收窄到 `(httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)` |
| `providers/positioning.py:800` | `fetch_simplify_cta_book` 返回缺失 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/thetadata.py:101` | `_get_client` 记录异常并返回失败状态 | **a** 边界保留，报告 `client_init_failed` |
| `providers/thetadata.py:114` | `_execute_with_retry` 记录异常并返回缺失 | **a** 边界保留，报告 `eod_request_failed` |
| `providers/thetadata.py:189` | `get_confirmed_latest_date` 记录异常并继续 | **a** 边界保留，报告 `eod_discovery_failed` |
| `providers/thetadata.py:269` | `preload_underlying_history` 记录异常并继续 | **a** 边界保留，报告 `history_preload_failed` |
| `providers/thetadata.py:478` | `get_risk_free_rate` 记录异常并继续 | **a** 边界保留，报告 `treasury_rate_failed` |
| `providers/thetadata.py:494` | `get_risk_free_rate` 记录异常并继续 | **a** 边界保留，报告 `sofr_fetch_failed` |
| `providers/treasury.py:47` | `_fetch_year_csv` 记录异常并继续 | **b** 收窄到 `(OSError, ValueError, HTTPException)` |
| `providers/treasury.py:57` | `_fetch_year_csv` 记录异常并继续 | **b** 收窄到 `(OSError, UnicodeError)` |
| `providers/treasury.py:141` | `_get_year_data` 跳过 | **b** 收窄到 `(OSError, UnicodeError)` |
| `scripts/backfill_skew.py:31` | `update_progress` 记录异常并继续 | **b** 收窄到 `(OSError, TypeError, ValueError)` |
| `scripts/backfill_skew.py:162` | `backfill_single_symbol` 记录异常并返回失败状态 | **a** 边界保留，报告 `backfill_date_failed` |
| `scripts/backfill_skew.py:249` | `run_backfill` 记录异常并返回失败状态 | **a** 边界保留，报告 `backfill_failed` |
| `scripts/maintain_db.py:34` | `_has_nbbo_mid_violation` 损坏的报价 JSON 判为无违规 | **c** 三态检查返回 None，统计 unreadable_quote_audit |
| `scripts/maintain_db.py:116` | `run_maintenance` 损坏的告警被清为空列表 | **c** 保留 unreadable_snapshot_warnings 标记 |
| `scripts/repair_options.py:157` | `run_plan` 返回失败状态 | **a** 边界保留，报告 `repair_window_failed` |
| `scripts/repair_options.py:174` | `run_plan` 向上抛出 | **a** 边界保留，报告 `verification_failed` |
| `scripts/test_thetadata.py:41` | `test_symbol` 返回失败状态 | **a** 边界保留，报告 `eod_probe_failed` |
| `scripts/test_thetadata.py:50` | `test_symbol` 返回失败状态 | **a** 边界保留，报告 `eod_probe_failed` |
| `scripts/test_thetadata.py:61` | `test_symbol` 返回失败状态 | **a** 边界保留，报告 `eod_probe_failed` |
| `scripts/test_thetadata.py:74` | `test_symbol` 返回失败状态 | **a** 边界保留，报告 `eod_probe_failed` |
| `scripts/test_thetadata.py:81` | `test_symbol` 返回失败状态 | **a** 边界保留，报告 `eod_probe_failed` |
| `services/calendar_service.py:250` | `sync_upcoming_earnings` 返回失败状态 | **b** 收窄到 `(httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)` |
| `services/calendar_service.py:302` | `_sync` 失败时扫描和写入计数均为 0 | **c** 两个计数为 None，earnings_sync_failed |
| `services/cds_service.py:61` | `load_cds_entity_configs` 记录异常并继续 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `services/cds_service.py:143` | `_run_refresh_thread` 记录异常并返回失败状态 | **a** 边界保留，报告 `cds_refresh_failed` |
| `services/cds_service.py:204` | `run_refresh_sync` 记录异常并继续 | **a** 边界保留，报告 `dtcc_date_failed` |
| `services/cds_service.py:507` | `get_dashboard` 记录异常并继续 | **b** 收窄到 `SQLAlchemyError` |
| `services/cds_service.py:640` | `get_entity_history` 跳过 | **b** 收窄到 `SQLAlchemyError` |
| `services/dashboard_service.py:167` | `_enrich_records_from_history` 跳过 | **b** 收窄到 `SQLAlchemyError` |
| `services/dashboard_service.py:175` | `_enrich_records_from_history` 跳过 | **b** 收窄到 `SQLAlchemyError` |
| `services/desktop_notifications.py:82` | `mac_notification` 返回失败状态 | **a** 边界保留，报告 `mac_notification_failed` |
| `services/liquidity_service.py:157` | `_run_refresh_job` 记录异常并返回失败状态 | **a** 边界保留，报告 `liquidity_sync_failed` |
| `services/notification_service.py:397` | `send_webhook_notification` 返回失败状态 | **b** 收窄到 `(OSError, ValueError, HTTPException)` |
| `services/notification_service.py:430` | `send_windows_toast` 返回失败状态 | **b** 收窄到 `(OSError, subprocess.SubprocessError, ValueError)` |
| `services/notification_service.py:764` | `generate_grounded_ai_brief` 记录异常并返回失败状态 | **b** 收窄到 `(OSError, HTTPException, ValueError, TypeError, KeyError, IndexError, AttributeError)` |
| `services/open_sync.py:110` | `sync_on_open` 记录异常并返回失败状态 | **a** 边界保留，报告 `open_sync_failed` |
| `services/positioning_service.py:77` | `_lookup_prior_price` 返回缺失 | **b** 收窄到 `(ValueError, TypeError, OverflowError)` |
| `services/positioning_service.py:155` | `_runner` 记录异常并返回失败状态 | **a** 边界保留，报告 `positioning_sync_failed` |
| `services/positioning_service.py:464` | `_build_cta_history_points` 跳过 | **b** 收窄到 `(ValueError, TypeError, OverflowError)` |
| `services/positioning_service.py:528` | `get_dashboard` 截止日无效时展示不限期历史 | **c** 不展示无法确定窗口的历史，invalid_history_anchor |
| `services/positioning_service.py:577` | `get_dashboard` 记录异常并继续 | **b** 收窄到 `(ValueError, TypeError, KeyError, AttributeError)` |
| `services/positioning_service.py:606` | `get_dashboard` 报告日期解析失败保留 False | **c** 过期标记为 None，invalid_cftc_date |
| `services/positioning_service.py:612` | `get_dashboard` 行情日期解析失败保留 False | **c** 过期标记为 None，invalid_cta_date |
| `services/positioning_service.py:672` | `get_cta_history` 日期解析失败放宽 CTA 历史范围 | **c** 拒绝无效窗口，422 invalid_cta_anchor |
| `services/positioning_service.py:695` | `get_cftc_history` 日期解析失败放宽 CFTC 历史范围 | **c** 拒绝无效窗口，422 invalid_cftc_anchor |
| `services/refresh_service.py:171` | `_run_refresh` 记录异常并返回失败状态 | **a** 边界保留，报告 `refresh_failed` |
| `services/refresh_service.py:258` | `run_refresh_sync` 记录异常并返回失败状态 | **a** 边界保留，报告 `unexpected_error` |
| `services/refresh_service.py:369` | `_compute_term_iv90` 继续处理 | **a** 边界保留，报告 `chain_fetch_failed` |
| `services/refresh_service.py:419` | `_compute_term_iv90` 记录异常并继续 | **a** 边界保留，报告 `term_computation_failed` |
| `services/refresh_service.py:463` | `process_symbol` 返回失败状态 | **a** 边界保留，报告 `underlying_fetch_failed` |
| `services/refresh_service.py:477` | `process_symbol` 返回失败状态 | **a** 边界保留，报告 `expirations_fetch_failed` |
| `services/refresh_service.py:493` | `process_symbol` 记录异常并返回缺失 | **a** 边界保留，报告 `option_chain_fetch_failed` |
| `services/refresh_service.py:560` | `_single_expiry` 继续处理 | **a** 边界保留，报告 `chain_candidate_failed` |
| `services/scheduler_service.py:71` | `_loop` 记录异常并返回失败状态 | **a** 边界保留，报告 `scheduler_tick_failed` |
| `services/scheduler_service.py:115` | `_wait_and_notify` 记录异常并返回失败状态 | **a** 边界保留，报告 `notification_failed` |
| `services/valuation_service.py:222` | `_run_refresh_job` 记录异常并返回失败状态 | **a** 边界保留，报告 `valuation_sync_failed` |
| `services/workspace_service.py:64` | `list_watchlist_groups` 损坏的自选股当空列表 | **c** symbols 为 None，unreadable_watchlist |
| `services/workspace_service.py:648` | `_run` 记录异常并返回失败状态 | **a** 边界保留，报告 `backfill_failed` |
| `services/workspace_service.py:700` | `fetch_multi_tenor_term_structure` 返回失败状态 | **a** 边界保留，报告 `eod_inputs_failed` |
| `services/workspace_service.py:720` | `fetch_multi_tenor_term_structure` 继续处理 | **a** 边界保留，报告 `chain_fetch_failed` |
