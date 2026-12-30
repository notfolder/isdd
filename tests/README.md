# 単体テストと、文書の規則との対応

チェッカーは `shared/references/` の文書の規則を読む側なので、テストは**文書の規則から**書く。
規則を足したり変えたりしたら、この表に行を足し、対応するテストを書く（2026-11-03、変更設計書の「対応だけの差し替え」を
チェッカーが削除扱いにした見逃しを受けて決めた）。

実行: `python3 -m unittest discover -s tests -t tests -q`（複数の Python の版で回すなら `bash tools/test_pythons.sh`）。

## 変更フローの書き方（design-chapters.md「変更フローで足すこと」、id-definitions.md「変更管理ルール」）

| 規則 | チェッカー | テスト |
|---|---|---|
| すべての設計要素に [追加] か [削除] を書く。中身が変わる要素は旧要素を [削除]、新要素を [追加] | trace_map_checker | `test_active_change_adds_design_ids`、`test_active_change_deleted_id_left_in_map_is_warning` |
| 要件との対応だけを差し替える要素は、第 11 章で同じ ID を [削除]（旧い対応）と [追加]（新しい対応）の 2 行に書く。要素は残る | trace_map_checker | `test_mapping_only_change_is_not_a_deletion` |
| ファイルを消してクラスを別のファイルへ移すと、第 7 章の旧い行が [削除]、新しい行が [追加]。クラスは残る | trace_map_checker | `test_id_on_unchanged_row_is_not_a_deletion_and_mixed_row_warns`（同じ判定） |
| 変更しない既存の設計 ID でも変更要件を受けるものは「変更なし（既存）」の行で書く | trace_map_checker | `test_id_on_unchanged_row_is_not_a_deletion_and_mixed_row_warns` |
| 旧要素を [削除]、新要素を [追加] に**分けて**書く（同じ行に両方書かない） | trace_map_checker、rq_ds_link_checker | `test_id_on_unchanged_row_is_not_a_deletion_and_mixed_row_warns`（警告）、`test_mixed_tag_line_is_read_as_active` |
| 変更設計書の [削除] 行は読まない。正本には区分を書かない（正本の「[削除]」の文字は内容） | rq_ds_link_checker、trace_map_checker | `test_deleted_lines_are_ignored_in_change_documents`、`test_canonical_line_with_literal_deleted_word_is_kept` |
| 変更設計書が既存の要件を参照しても、`--base` の正本にあれば未定義参照にしない | rq_ds_link_checker | `test_base_requirements_resolve_existing_references` |
| `docs/active_change` が無ければ正本だけで判定する。指す先に変更設計書が無ければエラー | trace_map_checker | `test_absent_pointer_checks_canonical_only`、`test_active_change_pointer_to_missing_design_is_error` |
| 不具合修正で設計を変えない場合は、変更のディレクトリに `bug_report.md` だけがある。変更設計書が無くてもエラーにせず、正本だけで判定する（spec-bugfix.md） | trace_map_checker、acceptance_checker | `test_bug_report_without_change_design_checks_canonical_only`、`test_bug_report_only_change_uses_canonical` |
| 要件の意味が変わる場合は旧 ID を `deprecated`（[削除]）にし、新 ID を [追加] する | rq_integrity_checker | `test_change_document_skips_bz_check`（区分の検出） |

## 要件定義書の章立て（requirements-chapters.md、requirements-hearing.md「依頼文に無い決め事」）

| 規則 | チェッカー | テスト |
|---|---|---|
| 「1-2. 依頼に無く自分で決めた項目」の節を必ず置く（無ければ「無し」）。変更要件定義書も同じ | rq_integrity_checker | `test_missing_decided_items_section_fails`、`test_valid_document_passes` |
| 「確認の記録」がチェック済みの正本に、1-2 の表が残っていれば問題にする（表は履歴のフォルダの `decided_items.md` へ移す）。未チェックの文書、節が無い文書、変更要件定義書は問題にしない | rq_integrity_checker | `test_decided_items_table_in_confirmed_document_fails`、`test_decided_items_table_in_confirmed_change_document_passes` |
| 1-2 の表に「承認」の列があれば、行の数と「未確認」の行の数を出力に書く。「確認の記録」がチェック済みなのに「承認済」で始まらない行があれば問題にする。未チェックの文書と、承認の列が無い表（以前の版）は問題にしない | rq_integrity_checker | `test_unapproved_decided_item_in_confirmed_document_fails`、`test_decided_items_table_in_confirmed_change_document_passes`（3 列の表） |
| 問題が 0 件で「確認の記録」が未チェックのとき、点検のプロンプトを `review_prompts.md` に書き、応答の「お願い」に写す行（文書を読む依頼、画面イメージを見る画面、表の直し方の答え方、点検のファイルへのリンク）を出す。`--reverse` では、報告に写すリンクの 1 行だけを出す。プロンプトの文は出力に出さない（isdd-spec の SKILL.md「1 回目: 要件定義書の確認」、isdd-reverse-engineering の SKILL.md「次のステップ」）。変更要件定義書は 8 本、新しく書いた要件定義書は 7 本（正本・今のコードと比べる文と、変えない要件の文が無い）、`--reverse` は今のコードと比べる文。チェック済みの文書と `--require-confirmed` では書かない。書く場所は、正本（docs の直下）ならプロジェクトの `.history` の直下、ほかは文書と同じフォルダで、`--review-prompts` で変えられる | rq_integrity_checker | `test_review_prompts_are_written_to_a_file_while_unchecked`、`test_review_prompts_file_location`、`test_request_lists_the_screens_to_look_at`、`test_reverse_shows_only_the_review_line` |
| 1-2 の表に「重さ」の列があれば、値が 高・中・低 のどれかで、高・中・低 の順に並んでいることを確かめる（requirements-chapters.md の 1-2）。列が無い表（以前の版）は問題にせず、列を足す案内を出す | rq_integrity_checker | `test_decided_items_weight_values_and_order`、`test_decided_items_without_weight_column_are_all_shown` |
| 問題が 0 件で「確認の記録」が未チェックのとき、確認を求める応答に出す 1-2 の表の行を、番号（文書の表での行の順番）を付けて出す。出すのは、承認済みでない行のうち「高」の全部と、5 行に満たなければ表の上から 5 行になるまで。残りの件数を書く。重さの列が無い表は承認済みでない行を全部、表が無ければ「無し」。チェック済みの文書では出さない（isdd-spec の SKILL.md「1 回目: 要件定義書の確認」） | rq_integrity_checker | `test_shown_decided_items_follow_weight`、`test_decided_items_without_weight_column_are_all_shown` |
| 確認を求める応答で、文書を押して開ける Markdown のリンクで示す（isdd-spec の SKILL.md「1 回目: 要件定義書の確認」）。チェッカーが「文書のリンク: [プロジェクトからのパス](絶対パス)」を出し、空白は `%20` にする | rq_integrity_checker | `test_document_link_is_printed` |
| 設定の報告で、プロジェクトの設定ファイルを押して開ける Markdown のリンクで示す（isdd-settings の SKILL.md「報告」）。`--set` の出力の「に書いた」の行にリンクを出す | isdd_settings | `test_set_creates_file_and_replaces_row` |
| 末尾の「確認の記録」の節の状態（チェック済み / 未チェック / 節なし）を出力に書く。数えるのはこの節の中のチェック欄だけ | rq_integrity_checker | `test_confirmation_record_state_is_reported`、`test_checkbox_outside_confirmation_section_is_not_counted` |
| `--require-confirmed` を付けると、節があって未チェックのときだけ問題にする。節が無い文書（以前の版）は問題にしない | rq_integrity_checker | `test_require_confirmed_fails_only_when_unchecked`、`test_require_confirmed_passes_document_without_section` |
| 環境情報の追加スキルの名前が「1-1. 技術制約」に無ければ問題にする。名前があれば、追加スキルの「技術制約」の節で ` で囲んだ語が 1-1 に無いと問題にする（「適用条件に当たらない」と書いたものと、技術制約の節の外の語は求めない）。追加スキルが無いとき、「技術制約」が「無し」の追加スキル、変更要件定義書は確かめない（extension-rules.md「使い方: 環境情報」） | rq_integrity_checker | `test_extension_without_constraints_is_not_required`、`test_missing_extension_is_reported`、`test_copied_names_pass`、`test_name_without_backticked_words_is_reported`、`test_not_applicable_record_passes`、`test_name_outside_section_does_not_count`、`test_no_extension_no_message`、`test_change_document_is_not_checked` |
| GUI では、4-5 の表の画面ごと（変更要件定義書では [追加] の画面ごと）に、RQ-ID を含む小見出しと、その下に画面イメージのコードブロックを書く。小見出しの外の図（画面遷移図）は数えない。「確認の記録」の節が無い文書（以前の版）は確かめない | rq_integrity_checker | `ScreenImageTest` の各テスト |

## 設計へ回す事項（isdd-spec の spec-requirements.md「設計へ回す事項」、spec-design.md「4. 設計書の書き方」、build-review.md の手順 3）

| 規則 | チェッカー | テスト |
|---|---|---|
| 要件定義書の確認を求める応答に、件数とファイルのリンクを載せる。チェッカーが「設計へ回す事項: N 件 [プロジェクトからのパス](絶対パス)」を出す | design_carryover_checker | `test_count_and_link_are_printed` |
| 作り方の回答が 1 件も無ければファイルを作らない。ファイルが無いときは「設計へ回す事項: 無し」と出し、問題にしない | design_carryover_checker | `test_missing_file_is_not_an_issue` |
| 設計の段階が、行ごとに「設計の場所」を書く。`--design` を付けると、空の行を問題にする | design_carryover_checker | `test_empty_place_fails` |
| 「設計の場所」の設計 ID は設計書にあるもの。どの設計書にも無い設計 ID を問題にする。変更フローは変更設計書と正本の両方から探す | design_carryover_checker | `test_design_id_missing_from_design_fails`、`test_design_id_in_canonical_design_is_found_in_change_flow` |
| 設計 ID を付けない事項は設計書の節の名前を書く。節の名前だけの行は問題にせず、一覧に出す（実装後レビューが 1 行ずつコードで確かめる） | design_carryover_checker | `test_filled_rows_pass_and_section_only_rows_are_listed` |
| 表の列は「番号・事項・出どころ（問いと回答）・設計の場所」。「設計の場所」の列が無い表は問題にする | design_carryover_checker | `test_table_without_place_column_fails` |

## 元の要件と設計の見直し（isdd-spec の spec-review.md、requirements-hearing.md「要件に書くか、設計に書くか」）

| 規則 | チェッカー | テスト |
|---|---|---|
| 手掛かりのある行に判断が無ければ問題にする。用語の節と、この変更が消す要件は対象にしない | spec_review | `test_no_judgement`、`test_parts_marks_lines_and_skips_glossary`、`test_requirement_deleted_by_this_change_is_skipped` |
| 要件から消える値が設計に無ければ問題にする。値を置けなければ正本を変えない | spec_review | `test_value_not_in_design`、`test_value_is_not_removed_when_it_cannot_be_placed` |
| 同じ数を別の数え方（9 件と 9 本）で書いた所があれば、値が消えたことにしない | spec_review | `test_same_count_in_another_counter` |
| 元の要件は 1 つ分ずつ書き出し、その分の判断が合格するまで次を出さない | spec_review | `test_parts_come_one_at_a_time` |
| 上限・範囲などをぼかした言い方に変えない | spec_review | `test_vague_words` |
| 上限・期限・範囲の数は、境目ではない理由が無ければ要件から外せない。外したものは応答の表の先頭に出す | spec_review | `test_limits_stay_in_requirements` |
| 上限・期限・範囲の付かない数を要件に残すなら、理由を書く | spec_review | `test_kept_count_needs_a_reason` |
| 作り方の言葉（一般的なソフトウェアの用語）と、設計書の技術選定に出る製品の名前を要件に残すなら、言葉ごとに、できること・約束・境目のどれが変わるかを書く。用語集の見出しの語、技術制約などの前提の節に出る名前、テストのシナリオは対象にしない | spec_review | `test_kept_mechanism_needs_a_reason` |
| 1 つの文の 2 か所以上を直すなら、1 つの判断にまとめて文として書き直す。設計に書くという断りと、崩れた括弧を要件に残さない。置き場所は設計書の複数の行でもよい | spec_review | `test_a_sentence_is_rewritten_as_a_whole` |
| 要件の表の欄を空にする直しと、確かめ方の文を消す直しは合格しない | spec_review | `test_too_much_is_not_deleted` |
| 見直しで直した要件の行は、別のエージェントが読んで通すまで合格しない。見直した側の理由は見せず、文を直したら読み直させる | spec_review | `test_another_agent_reads_every_rewritten_line`、`test_integrity_check_waits_for_the_review` |
| 2 回差し戻された要件の行は元の文に戻し、応答の表に出す | spec_review | `test_a_line_refused_twice_is_put_back` |
| 設定値 `review.fix` が「一覧だけ」なら、直しの案を番号付きで出し、ユーザーが選んだ行だけを直す。選ばれなければ正本を変えない。設計書の写しは直さず、残った数だけを出す。2 回差し戻された案は出さない | spec_review、rq_integrity | `test_list_only_changes_nothing_until_chosen`、`test_list_only_changes_the_chosen_lines`、`test_list_only_leaves_copies_of_the_chosen_value`、`test_list_only_does_not_offer_a_line_refused_twice`、`test_list_only_heading_and_wrong_value`、`test_integrity_check_waits_for_the_review` |
| 「このまま」と残した設計の行も読ませる。2 回差し戻されたら、残った写しとして報告する | spec_review | `test_a_copy_left_as_it_is_is_read_too` |
| 同じ値の置き場所が設計書の 2 行に分かれたら、値を 1 行だけに残す | spec_review | `test_same_value_placed_in_two_rows` |
| 1 つの判断は 1 文まで。文を消せるのは段 1 だけで、理由を書く。段 3 と 5 も理由を書く | spec_review | `test_one_sentence_and_reason_to_delete`、`test_level4_cannot_be_deleted`、`test_no_destination_or_reason` |
| 移した値は設計書の「種類と値」に置く。無ければ 4-2 に作る。設計に値を決めている行がもうあれば、その行を使う | spec_review | `test_values_section_is_made_in_4_2`、`test_moved_value_goes_to_the_values_section`、`test_value_already_in_design` |
| 設計書の写しは 1 行ずつ判断する | spec_review | `test_copy_without_judgement_or_losing_words` |
| 正本への反映は実装後に 1 回だけ。変更で行の文が変わっていれば、直さずに報告する | spec_review | `test_all`、`test_apply_finds_the_right_one_of_identical_lines`、`test_apply_after_the_change_moved_or_rewrote_lines`、`test_apply_reports_a_line_rewritten_by_the_change` |
| 言葉を消す指示は「（消す: 理由）」と「消す（理由）」のどちらの形でも読み、指示の文字を正本に書かない。消した所の余分な読点と、名前を囲む記号を残さない | spec_review | `test_words_are_deleted_in_either_form`、`test_code_marks_are_not_left_behind` |
| 反映のあとに残っている値の写しを報告する | spec_review | `test_remaining_copy_is_reported` |
| 確認の応答に、消す文を先頭にして「設計へ移したもの」の表を出す | spec_review | `test_shown_puts_deleted_sentences_first`、`test_integrity_check_waits_for_the_review`、`test_value_change_shows_what_moved` |
| 足す行ごとに、似た既存の行を示し、「既存を直す」か「新しく足す」かの判断を求める。`\[追加\]` と書かれた行も読み、要件は要件の行とだけ比べて 10 件まで出す | spec_review | `test_near`、`test_near_reads_escaped_marks_and_only_requirements` |
| 別々の機能の似た行の組ごとに、「別」（両方にある操作と理由付き）か「同じ操作」の判断を求める。両方にある操作があるのに「別」にするときは、画面の章の行の番号を求める。機能一覧の行とその機能の説明は組にしない | spec_review | `test_same_pairs_need_a_decision`、`test_a_shared_operation_judged_apart_needs_a_screen_row`、`test_a_row_of_the_list_and_its_own_explanation_are_not_a_pair` |
| 同じ操作は、変更要件定義書に [削除] と [追加] で書き、別のエージェントが読んでから 1 件にまとめる。数と範囲を消さない。2 回差し戻された組はまとめない | spec_review | `test_same_operation_becomes_one_requirement`、`test_merging_keeps_the_rules`、`test_common_text_of_an_existing_requirement_is_copied`、`test_a_merge_refused_twice_is_given_up` |
| 「一覧だけ」ではまとめる案を番号で選ばせ、設計だけの変更では知らせるだけにする | spec_review | `test_list_only_offers_a_merge`、`test_value_change_only_tells_what_can_be_merged` |
| 確認待ちの変更要件定義書は、元の要件の見直しが終わるまで整合チェックに合格しない。以前の版の文書と確認済みの文書は対象にしない | rq_integrity、spec_review | `test_integrity_check_waits_for_the_review`、`test_integrity_check_finds_a_missing_confirmation_record` |
| 中身が変わっただけの ID は、同じ ID の [削除] と [追加] で書く。設計 ID は対応表に残せて、変更の文書どうしの対応も合格する | trace_map_checker・rq_ds_link_checker・parallel_change_checker | `test_same_id_is_replaced`（test_value_change.py） |
| 設計だけの変更は `value_change.md` と変更設計書だけで検査を通る | rq_ds_link_checker・trace_map_checker・parallel_change_checker・acceptance_checker | `test_checkers_run_without_change_requirements`（test_value_change.py） |

## 並行作業（isdd-build の build-review.md の手順 5 と手順 10、isdd-spec の SKILL.md「開始の判定」の 1）

見本は、2026-12-13 の並行作業の試し（21 組）の種類ごとに 1 つ。先の変更を既定のブランチに入れ、後の変更のブランチへ取り込んだリポジトリを、テストが一時フォルダに作る。

| 規則 | チェッカー | テスト |
|---|---|---|
| 関係の無い変更どうしは止めず、警告も出さない。分岐のあとで既定のブランチの要件定義書で変わった行を、節の名前を付けて全部出す | parallel_change_checker | `test_unrelated_changes_pass_and_changed_lines_are_listed` |
| 変更の文書が [追加] する ID が正本に既にあれば止める。同じ ID を [削除] と [追加] の 2 行で置き換える書き方は止めない | parallel_change_checker | `test_added_id_that_the_earlier_change_already_added_stops`、`test_replacing_a_row_with_the_same_id_is_not_an_existing_add` |
| 変更の文書が [削除] する ID・引用する ID が、正本にもこの変更の [追加] にも無ければ止める | parallel_change_checker | `test_deleted_and_cited_ids_that_the_earlier_change_removed_stop` |
| 先に入った変更が触れた ID（行が足された・消えた・文が変わった ID）を、この変更も [追加]・[削除] すれば止め、[追加] の行が引用するだけなら警告。区分は先頭のセルに書いても最後のセルに書いても読む | parallel_change_checker | `test_id_touched_by_the_earlier_change_stops_when_rewritten_and_warns_when_cited`、`test_cited_id_touched_by_the_earlier_change_warns` |
| 画面一覧の行か、画面の小見出しの下の画面イメージだけを先の変更が変えた画面を、この変更も書き換えれば止める | parallel_change_checker | `test_screen_row_or_screen_image_changed_by_the_earlier_change_stops` |
| 取り込みで対応表に同じ行が 2 つ、1 つのソースファイルに同じ名前の定義が 2 つできたら止める。分岐した点に既にあった重なりは数えない | parallel_change_checker | `test_same_row_and_same_definition_left_twice_by_the_merge_stop`、`test_duplicate_rows_that_were_already_in_the_base_are_not_reported` |
| 既定のブランチを取り込んでいなければ止める。`--reflected` は、反映のあとに既定のブランチが進んでいないかだけを確かめる | parallel_change_checker | `test_target_not_taken_in_stops_before_and_after_reflection` |
| 既定のブランチを 2 回取り込んでも、最初に分かれた点からの差で調べる | parallel_change_checker | `test_fork_point_is_kept_when_the_target_is_taken_in_twice` |
| 先に入った変更が触れた設計要素の関数を、この変更が足したコードが呼べば警告 | parallel_change_checker | `test_call_to_a_function_of_a_touched_design_element_warns` |
| 同じ非機能要件を、先に入った変更の文書とこの変更の文書の両方が引用すれば警告 | parallel_change_checker | `test_same_nonfunctional_requirement_cited_by_both_changes_warns` |
| 先に入った変更が ID の並びだけを変えた行を、この変更も書き換えれば警告（出し入れした ID を出す） | parallel_change_checker | `test_row_whose_id_list_the_earlier_change_extended_warns_when_rewritten` |
| git のリポジトリでない、変更の文書が無い、既定のブランチの上で作業しているときは、理由を出して検査を飛ばす（終了コード 0）。`scripts/isdd/` に source_scanner.py が無ければ、ソースの検査だけを飛ばす | parallel_change_checker | `test_skips_without_git_without_change_documents_and_on_the_target_branch`、`test_source_checks_are_skipped_without_the_scanner`、`test_others_skips_outside_git` |
| `others` は、既定のブランチに入っていないブランチの変更を一覧にし、この変更との重なり（両方が書き換える、片方が書き換えて片方が引用する）を出す。止めない | parallel_change_checker | `test_others_lists_unmerged_branches_and_overlaps` |

## 対応表の書式と粒度（trace-map-rules.md）

| 規則 | チェッカー | テスト |
|---|---|---|
| 列は DS-ID・修飾名・備考。`DS-MD` の行はファイルパスだけ、それ以外は `::名前` | trace_map_checker | `test_complete_map_passes_strict`、`test_ds_md_must_point_to_file` |
| 対応表の修飾名がコードに無ければエラー。設計書に無い DS-ID はエラー | trace_map_checker | `test_renamed_function_is_error`、`test_unknown_ds_id_is_error` |
| コードの公開要素が対応表に無ければ警告。内部関数とテストファイルは対象外 | trace_map_checker | `test_unregistered_public_function_is_warning`、`test_private_and_test_files_are_ignored` |
| 粒度 `class` では、クラスかファイルが登録済みなら公開関数を未登録と扱わない。設計書の `DS-FN` は粒度にかかわらず要る | trace_map_checker | `test_class_granularity_accepts_unmapped_methods` |
| 第 7 章の「実現する設計 ID」（`DS-MD` と同じ行の ID）は対応表に要る | trace_map_checker | `test_code_realized_id_on_ds_md_row_must_be_mapped` |
| E2E シナリオ（`DS-TS`）はテスト関数に結ぶ。テストファイルを指せるのは `DS-TS` の行だけ。テストディレクトリがあるのに 8-2 の `DS-TS` が無ければ警告 | trace_map_checker | `test_ds_ts_row_points_to_test_function`、`test_non_ts_row_must_not_point_to_test_file` |
| 言語ごとの確認の深さ: 波かっこの言語と Ruby はクラス・関数・メソッドまで読む（1 行に型とメンバーが並ぶ書き方、複数行の引数、コメントと文字列の中の宣言、拡張とトレイトの実装を含む） | source_scanner | `test_source_scanner.py` の言語ごとのテスト |
| TS のアロー関数は関数。C# などのクラス・メソッドも、改名を見落とすとエラー、足して登録しなければ警告。非公開の関数は警告を出さず、対応表に書けば存在を確かめる | trace_map_checker | `test_typescript_arrow_function_is_symbol`、`test_csharp_symbols_are_checked`、`test_private_member_is_not_warned_but_can_be_mapped` |
| 以前の版が受け付けていた、Java・TypeScript のメソッドの「ファイル::関数名」の行はエラーにしない | trace_map_checker | `test_plain_method_name_is_still_accepted_for_java` |
| C# などのテスト関数を `DS-TS` の行が指せる。存在しないテスト関数はエラー | trace_map_checker | `test_csharp_test_function_can_be_mapped` |
| 記号を抽出しない言語は、名前がファイルの中にあれば確認対象外、無ければエラー | trace_map_checker | `test_file_only_language_checks_name_in_file` |
| 走査の範囲は `--src`（ディレクトリかファイル）と `--exclude`（相対パスのグロブ）で決める。範囲の外は未登録にならない | trace_map_checker、dependency_checker | `test_source_file_as_scope_limits_scan`、`test_exclude_glob_skips_files`、`test_source_file_as_scope_checks_only_that_file` |
| エラーと警告があるときは「直し方」を出す（設計書に無い DS-ID は設計書を書き足さず isdd-spec へ、未登録は設計書の DS-ID で登録するか isdd-spec へ、改名は対応表も直す、コードに ID を書かない）。合格なら出さない。規則を指示ファイルに書かないので、チェッカーの出力で伝える（2026-12-02） | trace_map_checker | `test_unknown_ds_id_shows_fix_hint`、`test_unregistered_function_shows_fix_hint`、`test_renamed_function_shows_fix_hint`、`test_passing_map_shows_no_fix_hint` |

## 依存の規則（trace-map-rules.md「依存の規則」、design-chapters.md 第 7 章）

| 規則 | チェッカー | テスト |
|---|---|---|
| 規則が空、または規則ファイルが無ければ合格 | dependency_checker | `test_empty_rules_pass`、`test_missing_rules_file_passes` |
| `deny` は外部モジュール名（先頭一致）とプロジェクト内のパス。相対 import と絶対 import を解決する | dependency_checker | `test_python_deny_external_module`、`test_python_deny_project_dir_resolves_relative_and_absolute_imports` |
| `allow` は `from` 自身と allow 以外のプロジェクト内への依存を違反にし、外部モジュールは制限しない | dependency_checker | `test_python_allow_limits_project_imports_only` |
| `allow` が `[]` なら、`from` 自身のほかのプロジェクト内への依存をすべて違反にする。キーが無ければ確かめない | dependency_checker | `test_empty_allow_forbids_every_other_project_directory` |
| TypeScript の相対 import、Go のモジュールパス。読めない言語のファイルは違反にせず警告する | dependency_checker | `test_typescript_relative_import_is_resolved`、`test_go_module_import_is_resolved`、`test_unknown_language_is_warned_not_failed` |
| C#・Kotlin・PHP は名前空間・パッケージで、Swift・Ruby は型名の出現で、Rust・Dart・C は import のパスで、プロジェクト内の依存を決める | dependency_checker | `test_csharp_namespace_is_resolved_to_project_files`、`test_kotlin_and_php_packages_are_resolved`、`test_swift_type_name_is_resolved_to_project_files`、`test_ruby_constant_is_resolved_without_require`、`test_rust_dart_and_c_imports_are_resolved_to_files` |
| Swift・Ruby は、ほかのファイルが定義するグローバル関数（型に属さない関数）の呼び出しも、名前の出現で引く。同じ名前のメソッドがプロジェクトにある関数、非公開の関数、「.名前」の形、4 文字未満の名前は引かない | dependency_checker | `test_global_function_call_is_resolved_to_project_files` |
| Java は、パッケージの宣言と型名の索引で import・完全修飾・同じパッケージの型を引く（ソースの根が `src/main/java` でも引ける）。Kotlin・PHP は同じパッケージの関数の呼び出しも引く。Go はドット import、Rust は波かっこ・別名・重ねた `super`・`use` の無い `crate::`、PHP は先頭の `\\` と `require`・`include`、Dart は自分のパッケージを指す `package:` の import を引く | dependency_checker、source_scanner | `test_import_forms_found_by_hand_written_violations` |
| TypeScript は、ESM の書き方（`./x.js` で `x.ts` を指す）と `tsconfig.json`・`jsconfig.json` の `paths`（別名）を解決し、コメントと文字列の中の import を数えない。Python は `from .. import パッケージ` と、文字列で書く import（`importlib.import_module("a.b")`、`__import__("a.b")`）を引く | dependency_checker | `test_typescript_and_python_import_forms` |
| 依存先が、依存してはいけない先のファイルを再公開しているまとめのファイル（Dart の `export`、TypeScript の `export … from`、Python の `__init__.py` の import。何段でも）なら、違反にせず「判定できない依存」の警告を出す | dependency_checker | `test_reexporting_file_is_ambiguous_warning` |
| 名前だけの出現で引くのは、型の内側に定義されていない型だけ（内側の型は外側の名前を付けないと届かない）。Scala は、`package` を重ねて書く形を 1 つの名前空間として読み、外側のパッケージからの相対の名前（`service.X`）を引く。C / C++ は、include を書かずに呼んだ、ほかのファイルの関数（`static` を除く）を名前の出現で引き、宣言と定義（型のあとに名前が来る形）は数えない | dependency_checker、source_scanner | `test_nested_type_names_and_c_declarations` |
| 検査（対応表・依存・受け入れ判定・実装の完成度）は、実行しても、スクリプトの置き場所に `__pycache__` を作らない（プロジェクトの `scripts/isdd/` にでき、コミットに混ざるため） | trace_map_checker、dependency_checker、acceptance_checker、implementation_completeness_checker | `test_checkers_do_not_write_pycache`（test_source_scanner.py） |
| C# は、using を書かずに届く型（同じ名前空間、外側の名前空間、名前空間の無い型、別のファイルの `global using`、`*.csproj` の `<Using Include>`）を、型名の出現で引く。Kotlin・Scala・PHP は同じ名前空間（パッケージ）の型を引く | dependency_checker | `test_csharp_types_reachable_without_using` |
| `deny` の外部の名前は、名前空間でも型名でも書け、import が無くてもコード中の出現で拾う。コメントと文字列の中、プロジェクト内のパスと同じ語は拾わない | dependency_checker | `test_csharp_external_deny_by_namespace_and_type_name`、`test_project_path_in_deny_is_not_matched_as_a_name` |
| 判定できない依存（同じ名前空間を規則の違うディレクトリが持つ）は警告で、違反にしない | dependency_checker | `test_namespace_shared_by_layers_is_ambiguous_warning` |
| テストファイルの名前と、走査から外すディレクトリは `source_scanner.py` の 1 か所で決め、3 つのチェッカーが共有する。テストファイルはどの言語でも依存の規則の対象から外す。`bin`・`obj`・`target`・`vendor` は、同じ階層に印のファイル（`*.csproj`、`Cargo.toml`、`go.mod` など）があるときだけ外す | dependency_checker、trace_map_checker | `test_test_files_of_every_language_are_out_of_scope`、`test_build_output_and_vendored_dirs_are_skipped_only_with_marker`、`test_build_output_is_not_reported_as_unregistered` |
| 受け入れ判定は、各実行器が実際に出した結果（`tests/fixtures/results/`）を対応表の行に結ぶ: NUnit 3 形式（引数付きのテストはメソッド名で）、.NET の JUnit 形式（ファイルの行はクラス名で）、vitest と Playwright（classname のファイルのパス）、jest-junit（`file` 属性あり。無い既定の出力は結べず、設定の直し方を案内する）、Swift の XCTest | acceptance_checker | `RealFrameworkOutputTest` の 5 本 |
| Vue・Svelte は `<script>` の中身だけを TypeScript / JavaScript として読む（`<template>` と `<style>` の波かっこで数え違えない。位置と行番号は元のまま）。`<template>` だけのコンポーネントも、対応表に載せるものが無いファイルにしない。最上位の関数は未登録を警告し、最上位に無い名前は `<script>` にあれば確認対象外、無ければエラー。tree-sitter を聞かない。`<script>` の import を依存の規則で確かめ、`<template>` の中の文字は数えない | source_scanner、trace_map_checker、dependency_checker | `test_vue_and_svelte_read_script_block`、`test_template_only_component_has_code`、`test_vue_component_functions_are_checked`、`test_vue_and_svelte_script_imports` |
| 受け入れ判定は、結果の XML にテストファイルが無い LuaUnit の testcase を、名前が E2E のディレクトリの 1 つのファイルにだけあればそのファイルに結ぶ（2 つ以上にあれば結ばない。name の先頭の「表の名前.」は除く）。busted の classname（ディレクトリ.ファイル名_拡張子:行）はテストのディレクトリのファイルと照らして結ぶ | acceptance_checker | `test_luaunit_names_found_in_one_file`、`test_luaunit_name_in_two_files_is_not_matched`、`test_busted_file_rows` |
| 依存の規則（規則のファイル、設計書第 7 章の表）を `docs/active_change` なしに書き換えたコミットは止まる。空の規則へ書く初回、字下げだけの変更、登録があるとき、登録を消すコミットは通る | isdd_setup（pre-commit）、dependency_checker（`--guard`） | `test_pre_commit_stops_when_rules_file_is_rewritten`、`test_pre_commit_stops_when_design_rule_table_is_rewritten`、`test_pre_commit_allows_rule_change_with_active_change` |
| 設計書の「依存してよい先」が「無し」の規則に `"allow": []` を足すだけの変更は、登録が無くてもコミットと push を通す。設計書に「無し」が無い追加、ほかの書き換えが混じるもの、外す変更は止める | dependency_checker（`--guard`）、git_check | `test_pre_commit_allows_empty_allow_only_when_design_says_none`、`test_following_design_none_is_not_a_rewrite` |
| `isdd-setup` は `dependencies.json` の雛形を無いときだけ作り、`check.sh` が対応表チェックと依存チェックの両方を実行する | isdd_setup | `test_dependency_rules_template_created_and_kept`、`test_check_sh_runs_both_checkers_with_tests_and_granularity`、`test_check_sh_fails_on_dependency_violation` |
| 違反はコミット前のフックで止まり、`check.sh` とフックは止めた検査の名前と直す場所を出す。依存の違反の表示は、直せないときに依頼者へ報告することと、規則のファイルを書き換えないことを伝える | isdd_setup、dependency_checker | `test_pre_commit_stops_on_dependency_violation_and_names_the_check`、`test_check_sh_fails_on_dependency_violation` |

## 要件と設計の対応（design-chapters.md 第 11 章、requirement-exclusion.md）

| 規則 | チェッカー | テスト |
|---|---|---|
| 対応は第 11 章「要件と設計の対応表」の表だけで持つ。ほかの章の設計 ID が表に無ければ問題。表の章が無ければ問題 | rq_ds_link_checker | `test_short_ids_mapped_only_in_mapping_chapter_pass`、`test_design_id_missing_from_mapping_chapter_fails`、`test_mapping_outside_mapping_chapter_is_ignored`、`test_missing_mapping_chapter_fails` |
| `RQ-BK`・`RQ-BZ`・`RQ-EF` は設計の対応を求めない | rq_ds_link_checker | `test_context_ids_need_no_design` |
| 対応の無い要件 ID・設計 ID、要件定義書に無い要件 ID への参照は問題 | rq_ds_link_checker | `test_unmapped_requirement_fails`、`test_unmapped_design_fails`、`test_undefined_reference_fails` |
| 「11-1. 除外要件」の要件 ID には対応を求めない。節は次の見出しで終わる | rq_ds_link_checker | `test_excluded_requirement_is_not_unmapped`、`test_exclusion_section_ends_at_next_heading` |

## 要件 ID（id-definitions.md、requirements-chapters.md）

| 規則 | チェッカー | テスト |
|---|---|---|
| `RQ-BK`・`RQ-BZ` 以外の要件には同じ行に `RQ-BK` を書く。対応する要件の無い `RQ-BK` は問題 | rq_integrity_checker | `tests/test_rq_integrity_checker.py` の各テスト |
| カテゴリの書式。変更要件定義書では `RQ-BZ` の存在確認を省く | rq_integrity_checker | 同上 |
| `RQ-FT`・`RQ-UI`・`RQ-EX` は第 7 章のいずれかのシナリオ（`RQ-TS`）の「検証する要件ID」に現れる。`RQ-NF`・`RQ-DT`・`RQ-OP` には求めない | rq_integrity_checker | `test_feature_without_scenario_fails`、`test_missing_verify_column_is_reported`、`test_non_feature_categories_do_not_need_scenario` |
| 「検証する要件ID」列の ID は `RQ-BK` との対応に数えない。正本でこの列にだけ現れる ID は未定義の参照 | rq_integrity_checker | `test_verify_column_does_not_count_as_bk_mapping` |
| 変更要件定義書では [追加] の `RQ-FT`・`RQ-UI`・`RQ-EX` にだけ `RQ-TS` を求める。列だけの差し替えは同じ `RQ-TS` を [削除]・[追加] の 2 行で書く。[削除] の行は数えない | rq_integrity_checker | `test_change_document_requires_scenario_for_added_features_only`、`test_change_document_does_not_require_bz` |
| 不具合の記録（見出し「不具合の記録」）は既存の要件 ID を引用するだけの文書。`RQ-BZ`・1-2 の節・受け入れテストの網羅を求めず、`RQ-BK` との対応は求める。`--base` があれば、引用した ID が正本に無いとエラー。[追加] の行があればエラー（spec-bugfix.md） | rq_integrity_checker | `test_bug_report_citing_existing_requirement_passes`、`test_bug_report_without_base_still_passes`、`test_bug_report_citing_unknown_requirement_fails`、`test_bug_report_with_added_row_fails`、`test_bug_report_without_bk_fails` |

## 受け入れ判定（trace-map-rules.md「受け入れ判定」、design-chapters.md 8-4、requirement-exclusion.md）

| 規則 | チェッカー | テスト |
|---|---|---|
| `DS-TS` ごとに合格・不合格・未実行を判定し、要件（`RQ-TS` 経由、`RQ-NF`・`RQ-DT`・`RQ-OP` は第 11 章から直接も）ごとに実装済み・不合格・未検証を Markdown の表で出す | acceptance_checker | `test_all_pass_is_implemented`、`test_failure_marks_requirement_and_strict_fails`、`test_missing_results_are_unverified` |
| テストファイルだけを指す行は、そのファイルの testcase が全部通れば合格 | acceptance_checker | `test_file_level_row_aggregates_file_testcases` |
| XML がコードより古ければ要再実行。既定は警告だけ、`--strict` で失敗 | acceptance_checker | `test_stale_results_require_rerun`、`test_failure_marks_requirement_and_strict_fails` |
| 除外要件（11-1）も判定の対象に残す（設計をまとめても検証は残る）。除外した要件を確かめるシナリオが無ければ未検証、11-1 に `RQ-TS` があれば警告。go test は名前だけ、JUnit（Java）はクラス名.メソッド名で結ぶ | acceptance_checker | `test_exclusion_keeps_verification_and_other_frameworks`、`test_excluded_requirement_without_scenario_is_unverified` |
| `DS-TS` は対応表の行ごとに判定してからまとめる。結果の無い行が 1 行でもあれば未実行、skipped が混ざる行は未実行 | acceptance_checker | `test_ds_ts_with_two_rows_needs_both_results`、`test_pass_and_skip_mixed_is_not_run` |
| 鮮度は testcase を出した XML ごとに見る（古い合格に無関係な新しい XML を足しても要再実行）。同じ testcase が複数の XML にあれば新しいほうを使う | acceptance_checker | `test_old_results_stay_stale_when_unrelated_new_xml_is_added`、`test_newer_result_of_same_testcase_wins` |
| `RQ-NF`・`RQ-DT`・`RQ-OP` も要件ごとの表に出す。テストの経路があれば E2E の結果、設計書 8-5 にあれば「確認済み（手動）」「未確認（手動）」、どちらも無ければ「検証方法なし」。未確認と検証方法なしは `--strict` でも失敗にしない（design-chapters.md 8-5） | acceptance_checker | `test_data_and_operation_requirements_are_listed` |
| `docs/active_change` があれば変更要件定義書・変更設計書の [追加] の行を重ね、[削除] の行にだけ現れる要件・RQ-TS・DS-TS は判定の対象から外す（[削除] と [追加] の両方に現れる ID は差し替えなので残す） | acceptance_checker | `test_active_change_overlay`、`test_active_change_deletion_drops_requirements` |
| pytest が無い Python では `unittest_junit.py` が JUnit XML を出す。テストディレクトリが無ければ判定を省く | unittest_junit、acceptance_checker | `test_unittest_junit_runner_output_is_readable`、`test_missing_test_dir_skips_judgement` |
| E2E のフォルダのテストファイルは、名前の型（`test_*.*`、`*Test.*`、`*.spec.*` など）か、ソースファイルの中のテストの印（`#[test]`、`@Test`、`[Fact]`、`it(`、シェルと Lua の `test_` で始まる関数の定義など）で数える | implementation_completeness_checker | `test_e2e_files_in_any_language_are_counted`、`test_e2e_files_with_test_marks_are_counted`、`test_helpers_and_results_alone_do_not_count` |
| 定義も実行文も無いファイル（空、コメントだけ、パッケージ・名前空間の宣言と import・再公開だけ）は、対応表に無くても未登録の警告を出さない。対応表に行があれば、ファイルがあることは確かめる。実行文や定数の定義があるファイルは警告する | trace_map_checker、source_scanner | `test_declaration_only_files_are_not_warned`、`test_files_with_code_are_still_warned` |
| 外部連携があるとき、`mock` モードの E2E は `e2e_isolated.py` で回す。git に入るファイルと無視されていない未コミットのファイルだけを複製し、名前を挙げたフォルダと環境変数だけを渡し、結果を `e2e/results/` へ戻し、コマンドの終了コードを返す。`isdd-setup` は外部連携があるときだけ複製する。実行の記録（`e2e/results/isolated_run.json`）を書き、受け入れ判定は、外部連携があるのに記録が無い・結果が記録より新しいときに警告を出す（`--strict` で失敗）（design-chapters.md 8-4） | e2e_isolated、isdd_setup | `test_copies_only_unignored_files_and_returns_results`、`test_passes_only_named_environment_variables`、`test_carried_directory_is_visible`、`test_returns_command_exit_code`、`test_not_a_git_repository_is_an_error`、`test_isolated_runner_only_with_external`、`test_external_project_needs_isolated_run_record` |
| `scripts/isdd/tree_sitter.json` に登録した拡張子は、tree-sitter と言語のパッケージの `tags.scm` で定義まで読む。登録が無ければ読まない。パッケージが無い、版が固定した版と違う、`tags.scm` が無いときは入れ方を出して止まる。同梱の処理で読む言語は登録できない（trace-map-rules.md「言語ごとの確認の深さ」） | source_scanner、trace_map_checker | `test_without_config_language_is_not_read`、`test_registered_language_is_scanned`、`test_missing_package_stops`、`test_version_mismatch_stops`、`test_package_without_tags_query_stops`、`test_bundled_language_cannot_be_registered`（`test_tree_sitter.py`。代役のパッケージで回す） |
| 流したときのファイルの中身の記録がある結果は、中身で判定する。テストファイルの変更はそのファイルだけ、宣言したファイルは宣言したテストだけ、製品のコード・宣言の無いファイル・依存とビルドの設定ファイルは全部。更新時刻だけの変更は要再実行にしない。追加・削除・改名も変更として扱い、git が無視するファイルは見ない（trace-map-rules.md「流し直すテストの決め方」） | e2e_state、acceptance_checker、e2e_run | `test_one_test_file_change_reruns_only_that_file`、`test_declared_helper_reruns_declared_tests_and_shows_spared`、`test_undeclared_helper_and_product_and_build_file_rerun_all`、`test_new_mtime_alone_is_not_stale`、`test_ignored_file_does_not_matter_but_new_deleted_renamed_and_older_content_do` |
| ソースとテストの外では、git に入っているファイルを、文書・ライセンス・道具の設定を除いて全部見て、変わったら全部を流し直す。git に入っていないファイルは数えない。前の版の記録とは 1 回だけ合わない | e2e_state、acceptance_checker、e2e_run | `test_tracked_file_outside_source_reruns_all`、`test_documents_and_tool_settings_outside_source_do_not_matter`、`test_untracked_file_does_not_matter_until_it_is_added`、`test_file_written_by_tests_does_not_loop`、`test_old_record_without_outside_files_reruns_once`、`test_results_without_record_compare_time_with_outside_files` |
| `tests` を空にした宣言のファイルは、変わっても E2E を流し直さず、名前と理由を出す。製品のコードが名前で参照していれば全部。製品が読む設定とデータに、テストを絞る宣言は使わない | e2e_state、acceptance_checker | `test_file_declared_as_unused_is_spared_with_its_reason`、`test_narrowing_declaration_for_settings_is_not_used` |
| 対応表に載せた単体・結合テストのフォルダの変更では E2E を流し直さない。単体・結合テストは、宣言があっても流す | e2e_state、e2e_run | `test_mapped_unit_test_folder_does_not_rerun_e2e_but_settings_rerun_both`、`test_only_the_test_folder_is_excluded` |
| コミットの検査は、取り出していない画像、リンク、サブモジュールも、コミットに入る中身で比べ、手で実行した検査と同じ判定になる | git_check、e2e_state | `test_commit_check_agrees_on_files_outside_source`、`test_commit_check_without_record_keeps_file_times` |
| 宣言に無いテストが名前で参照していれば足す。製品のコードから名前で参照されていれば全部にする。当たるファイルの無い宣言はエラーにする。コメントの中の名前と、別の言語のファイルに出てくる小文字の 1 語だけの名前は数えない | e2e_state | `test_plain_word_in_another_language_is_not_a_reference_but_type_name_is`、`test_missing_declaration_is_found_by_name`、`test_helper_used_through_another_declared_helper`、`test_declared_file_named_in_product_or_undeclared_helper_reruns_all`、`test_names_in_comments_are_not_references`、`test_bad_declarations_are_errors` |
| 記録の無い結果は更新時刻で判定する（依存とビルドの設定ファイルも見る）。記録のある結果より古い、記録の無い結果は使わない。記録のあとに書き換えられた XML は使わない | acceptance_checker | `test_results_without_record_use_mtime`、`test_old_plain_result_does_not_override_record`、`test_overwritten_result_is_not_trusted` |
| `e2e_run.py` は、不合格・未実行・要再実行のテストファイルだけを流し、前の結果と合わせて判定できる。途中で止めても終わったファイルの結果が残り、後片付けを待って終わり、続きから流れる。同時に 2 つは動かない。流している間に変わったら、その結果を使わない。結果の XML ができなければエラー | e2e_run、unittest_junit、e2e_isolated | `test_rerun_only_stale_files_passes_as_a_whole`、`test_interrupt_keeps_finished_files`、`test_all_resumes_after_interrupt_and_finishes`、`test_change_during_run_is_not_used`、`test_named_files_zero_match_and_empty_command_are_errors`、`test_command_without_result_is_an_error`、`test_process_death_blames_the_running_file_and_continues`、`test_isolated_copy` |
| 最後の実行で流した E2E のファイル数（一部だけなら名前も）と、前の結果を使ったファイル数を、最終報告の「チェッカーの結果」に写す行として「最終報告に貼る部分」に出す | acceptance_checker、e2e_run | `test_report_says_which_results_were_reused` |
| 設計書 8-2 で「公開前」の `DS-TS` は、変更の完了では合格を求めず「公開前に確認」と出す。`--release` では合格と、全部を流し直した結果を求める | acceptance_checker、e2e_run | `test_release_group` |
| 同じ中身で落ちたあとに合格したテストは、合格にして「不安定」と出す。XML に失敗が無くても、終了コードが 0 でなければ不合格 | acceptance_checker、e2e_run | `test_only_failed_file_reruns_and_same_content_retry_is_unstable`、`test_exit_code_without_failure_is_not_a_pass` |
| `subTest`・`setUpClass`・`setUpModule`・読み込み・後片付けの失敗は不合格。ファイルのテストの一部しか結果が無ければ未実行。時刻は testsuite ごとに見る。対応表に結べない失敗は警告（`--strict` で失敗） | acceptance_checker、unittest_junit | `test_subtest_failure`、`test_class_and_module_setup_and_import_failure`、`test_partial_file`、`test_each_testsuite_has_its_own_time`、`test_unmapped_failure`、`test_teardown_failure_after_pass_in_one_xml` |
| `isdd-setup` は `e2e_run.json` と `e2e_inputs.json` の雛形を、無いときだけ作る。push の検査は、一時フォルダでも git に入るファイルの一覧で中身を比べる | isdd_setup、git_check | `test_e2e_templates_are_created_once`、`test_push_check_uses_the_listed_files_for_fingerprints` |
| 記録のあるテストファイルの結果は、その記録の XML だけから読む。同じ名前のテストが別のファイルや古い XML にあっても、失敗を隠さない。1 つのプロセスで流している間にコードが変わったら、後ろのファイルの結果も使わない。リンクは行き先の中身も見る | acceptance_checker、e2e_run、e2e_state | `test_change_during_one_process_discards_all_later_files`、`test_partial_name_match_does_not_cover_another_file`、`test_same_title_in_two_files_keeps_the_failure`、`test_older_plain_result_does_not_hide_recorded_failure_without_file_names`、`test_symlink_target_content_matters`、`test_exit_code_with_skip_is_still_a_failure`、`test_comment_removal_keeps_code`、`test_deselected_test_in_recorded_result_is_not_run`、`test_imported_test_class_belongs_to_its_own_file` |
| 流し直しは必ず終わる: 落ちるファイルが先頭にあっても後ろを流す、ファイルの分からない結果、引き継いだフォルダ、サブモジュール、テストの無い `test_` のファイル、消えたファイルのある `--all`。止めたら子のプロセスの組が終わるまで待ち、tearDown を通す。設定の型の誤りは直し方を出す | e2e_run、e2e_state、unittest_junit | `test_batch_without_file_names_finishes`、`test_isolated_with_carried_source_and_submodule_and_tracked_results`、`test_all_is_finished_when_the_rest_is_deleted`、`test_broken_first_file_does_not_block_the_rest`、`test_helper_named_like_a_test_is_not_a_test_file`、`test_stop_waits_for_the_whole_group_and_runs_teardown`、`test_wrong_types_in_settings` |
| 外部連携があるとき、複製で流していないテストファイルがあれば警告し、`e2e_run.py` が流し直す。「流す時点」は「公開前」で始まるセルだけを公開前とし、「毎回」と「公開前」が同じテストファイルにあればエラーにする | acceptance_checker、e2e_run | `test_results_outside_the_copy_are_reported_and_rerun`、`test_release_column_is_read_exactly_and_files_are_not_mixed` |
| 結果の XML の、時刻帯の無い時刻は、その場所の時刻と協定世界時の両方で読み、結果のファイルの更新時刻に近いほうを採る（.NET の JUnit 形式の出力と bats は協定世界時で書く） | acceptance_checker | `test_naive_utc_timestamp_is_not_stale` |
| シェルのテスト（`*.bats`）と、`*_test.sh`・`*_spec.lua`・`*_test.lua`・`*_test.exs` をテストファイルとして扱う。bats の結果（classname がファイル名）をテストファイルの行に結ぶ | source_scanner、acceptance_checker、implementation_completeness_checker | `test_bats_file_rows`、`test_e2e_files_with_test_marks_are_counted` |
| tree-sitter を使う案を出す前に、言語のパッケージに定義を拾う問い合わせ（`queries/tags.scm` か `TAGS_QUERY`）があるかを、入れずに確かめる。あれば終了コード 0、無ければ 1、確かめられなければ 2（spec-design.md「2. 技術選定と設計の判断」） | tree_sitter_probe | `test_package_with_tags_is_usable`、`test_package_without_tags_is_not_usable`、`test_unreadable_file_is_unknown` |
| 関数まで読めない言語のソースがあるのに、tree-sitter を使うか使わないかが `scripts/isdd/tree_sitter.json`（`languages` か `unused`）に記録されていなければ、対応表チェックが警告を出す（`--strict` で失敗） | trace_map_checker、source_scanner | `test_file_only_language_checks_name_in_file` |
| 依存チェックは、tree-sitter で読む言語で、同じ言語のほかのファイルが定義する型・モジュールの名前の出現を依存として引く。登録したのにパッケージが無ければ止まる | dependency_checker、source_scanner | `test_dependency_checker_finds_type_name_dependency` |
| `--strict` のとき、出力の末尾に最終報告に貼る部分を出す。未マッピング一覧は 6 列の表で、該当が無くても「該当なし」の行と作りすぎの件数を出す。状態は、対応表に無い実装要素が「対応表未登録」、対応表の DS-ID が設計書に無ければ「設計未定義」、設計書第 11 章の RQ-ID が要件定義書に無ければ「要件未定義」。要件ごとの判定は合格以外の行だけ、無ければ「N 件すべて合格」（build-review.md の手順 6、isdd-build と isdd-spec の SKILL.md の「報告と引き渡し」のひな形） | acceptance_checker | `test_no_unmapped_prints_table_with_none_row`、`test_unregistered_function_is_listed`、`test_undefined_design_and_requirement_are_listed`、`test_only_rows_other_than_passed_are_listed` |
| `check.sh` は受け入れ判定を `--junit "<E2E>/results/*.xml"` で呼び、`.gitignore` に `<E2E>/results/` を 1 回だけ足す。既定では止めず `--strict` で失敗 | isdd_setup | `test_check_sh_runs_acceptance_checker_and_ignores_results`、`test_check_sh_acceptance_is_warning_unless_strict` |

## 実装完了チェックと複製（design-tasks-rules.md、CLAUDE.md）

| 規則 | 対象 | テスト |
|---|---|---|
| docker compose・初期ユーザー・E2E の要否は `completeness.json` の実行形態・認証・外部連携で切り替える | implementation_completeness_checker | `tests/test_implementation_completeness_checker.py` |
| E2E のテストファイルは、言語を問わない名前の型（`test_*.*`、`*_test.*`、`*.spec.*`、`*.test.*`、`*_spec.*`、`*Test.*`、`*Tests.*`、`*.feature`）で数える。技術は設計で選ぶので、特定の言語の書き方に限らない（2026-11-29、Node.js の `test_*.js` を数えなかった不具合） | implementation_completeness_checker | `test_e2e_files_in_any_language_are_counted` |
| 補助のファイル（`helpers.js` など）、結果の置き場所（`results/`）、`__pycache__` の中のファイルだけでは、E2E のテストファイルがあるとみなさない | implementation_completeness_checker | `test_helpers_and_results_alone_do_not_count` |
| `isdd-setup` は指示ファイル（`AGENTS.md`・`CLAUDE.md`）を作らず、利用者の文に触らない。以前の版が追記したマーカー付きの規則だけを消し、見出ししか残らないファイルは消す。片方がもう片方へのリンクならファイルは消さない（isdd は特定のエージェントに依存しない。2026-12-02） | isdd_setup | `test_does_not_create_instruction_files`、`test_user_instruction_files_untouched`、`test_old_rules_block_removed_and_user_text_kept`、`test_old_rules_only_file_removed`、`test_old_rules_removed_through_symlink_without_deleting` |
| `isdd-setup` は値を渡さなくても道具を置き、検査の対象（ソースディレクトリの一覧・粒度・E2E）を `scripts/isdd/targets.json` に持つ。`check.sh` は値を書かずに読む。値を渡さない再実行は値を変えず、以前の版の `check.sh` に書いた値は移す。`completeness.json` は `--runtime` などを渡したときだけ書く | isdd_setup、isdd_targets | `test_without_values_places_tools_and_empty_list`、`test_rerun_without_values_keeps_values`、`test_values_move_from_old_check_sh`、`test_check_sh_runs_both_checkers_with_tests_and_granularity`、`test_source_dir_with_space` |
| 一覧が空のあいだ、ソースらしいファイルが無ければ検査をせずに通し、あれば止める。isdd の道具・文書・隠しフォルダ・`external/[システム名]/` の `src` 以外・依存のフォルダは数えない。一覧があるのに対応表が無ければ止める。実装の前の確かめ（`show`）は一覧が空ならエラー | isdd_targets、isdd_setup | `test_empty_list_without_source_passes`、`test_empty_list_ignores_tools_docs_hidden_and_external_research`、`test_empty_list_with_source_is_rejected`、`test_list_without_trace_map_is_rejected`、`test_show_fails_when_list_is_empty` |
| ソースディレクトリに `scripts` を入れても、プロジェクトの根の `scripts/isdd/` は対応表チェックにも依存チェックにも入れない | source_scanner、trace_map_checker、dependency_checker | `test_isdd_tools_are_not_checked_when_scripts_is_a_source_dir` |
| isdd 以外のフックのファイルには触れない。git 2.54 以降なら git の設定（`hook.isdd-*`）に登録し（引数はコマンドに書かない）、再実行で登録を増やさず、ファイルを置けるようになったら登録を外す。古い git なら足す 1 行を報告する。`core.hooksPath` がリポジトリの中でファイルが無ければ置き、外なら置かない | isdd_setup | `test_existing_foreign_hook_is_kept`、`test_existing_foreign_hook_is_kept_and_config_hook_is_registered`、`test_config_hook_is_removed_when_file_can_be_installed`、`test_hooks_path_setting_skips_install_and_reports_the_place`、`test_hooks_path_inside_repository_is_installed`、`test_hooks_path_inside_repository_keeps_foreign_hook` |
| `skills/` の複製は `shared/` と一致させる。`metadata.version` は全スキルで揃える。リポジトリ直下の `LICENSE` を各スキルの直下へ複製する | tools/build_skills.py | `tests/test_build_skills.py` |
| 規則文書が名前で指す参照文書は、同じスキルに複製されているか、どのスキルの文書か（「isdd-spec の」など）を書いてある。ファイル名に続けて書いた「節の名前」は、その文書の見出しにある。使われない参照文書を置かない | shared/manifest.json | `tests/test_reference_links.py` |
| 最終報告の使い方とひな形は、isdd-build と isdd-spec の SKILL.md の「報告と引き渡し」に 1 字も違わずに置き、final-report.md にひな形を残さない。acceptance_checker の「最終報告に貼る部分」の見出しと表はひな形にある | skills/*/SKILL.md、acceptance_checker | `tests/test_final_report_template.py` |

## 分かっている限界（テストで守っていないこと）

- 変更要件定義書だけでは、要件をすべて消した業務課題を「対応する要件が無い `RQ-BK`」として報告できない（変更文書は変えない要件を書かないため）。正本へ反映した後に `rq_integrity_checker.py docs/requirements.md` を実行して拾う（build-review.md の手順 10）。

## 追加スキルの探し方（extension-rules.md「追加スキルとは」「探し方」、extension-authoring.md「追加スキルの書き方」）

| 規則 | スクリプト | テスト |
|---|---|---|
| 追加スキルが 1 つも無くてもエラーにしない | isdd_ext_list | `test_no_extension_is_not_an_error` |
| `isdd-ext-` で始まり、frontmatter に `metadata.isdd-ext`（`environment`・`connector`・`workflow`・`settings`）があるものだけを追加スキルとして読む。種類と版を出す | isdd_ext_list | `test_project_extension_is_found_with_kind_and_version`、`test_skills_without_prefix_or_declaration_are_ignored_or_reported` |
| `name` がフォルダ名と違うもの、`connector` で `metadata.system` が無いものは読まずに警告する | isdd_ext_list | `test_name_must_match_directory`、`test_connector_requires_system` |
| 同じ名前の追加スキルは、プロジェクトの側をホームの側より優先する。`.claude/skills` が `.agents/skills` へのリンクでも二重に数えない | isdd_ext_list | `test_project_takes_precedence_over_user_scope`、`test_symlinked_skill_root_is_not_counted_twice` |
| ホームの追加スキルも探す。`ISDD_EXT_NO_USER=1` で探さない（評価に利用者の追加スキルを混ぜないため）。`ISDD_EXT_PATH` のフォルダを最優先で探す | isdd_ext_list | `test_user_scope_is_found_and_can_be_disabled`、`test_extra_path_is_searched_first` |
| `workflow` で `metadata.service` が無いものは読まずに警告する。`settings` は `metadata.parent` を一覧に出す | isdd_ext_list | `test_workflow_needs_service`、`test_settings_parent_is_listed` |
| Git のリポジトリの中では、カレントディレクトリからリポジトリのいちばん上までの親フォルダも、近い順に探す（Codex が親フォルダまでスキルを読むため）。リポジトリの外では親フォルダを探さない | isdd_ext_list | `test_repository_root_is_searched_from_subdirectory`、`test_nearer_folder_takes_precedence_inside_repository`、`test_parent_is_not_searched_outside_repository` |
| リポジトリの見本（`extensions/` の 2 つ。作業の決まりの見本 3 つは `notfolder/isdd-extensions`）は宣言の決まりを満たす | isdd_ext_list | `test_sample_extension_in_repository_is_valid` |
| 更新が届かない入れ方を警告する（GitHub から `skills/` の外の場所を入れた、手元のフォルダから入れて元の版と違う・元のフォルダが無い）。決まった置き場所から入れたもの、出どころの記録が無いものは警告しない。警告しても使うのはやめない | isdd_ext_list | `test_github_install_from_skill_layout_is_not_stale`、`test_github_install_outside_skill_layout_is_stale`、`test_local_install_with_same_version_is_not_stale`、`test_local_install_with_different_version_is_stale`、`test_local_install_with_missing_source_is_stale`、`test_extension_without_source_record_is_not_stale` |

## 追加スキルの書き方（extension-authoring.md「追加スキルの書き方」、external-credentials.md）

| 規則 | スクリプト | テスト |
|---|---|---|
| 宣言と種類ごとの見出しがそろっていれば合格 | isdd_ext_check | `test_valid_environment_and_connector_pass`、`test_sample_extensions_in_repository_pass_as_public` |
| `workflow` には `metadata.service` と作業の決まりの見出しが要る | isdd_ext_check | `test_workflow_needs_service_and_headings` |
| 手順を持つ追加スキルの設定名は `[スキル名から isdd-ext- を除いたもの].[項目]`。既定値は `` `値` ``・`なし（必須）`・`なし（任意）` のどれか | isdd_ext_check | `test_setting_name_must_have_skill_prefix`、`test_setting_default_must_use_fixed_words` |
| `settings` の固定は「はい」か「いいえ」。`parent` は自分を指さない | isdd_ext_check | `test_settings_fixed_column_and_self_parent` |
| 例示用のドメイン（`example.com` など）の URL は組織に固有の値とみなさない | isdd_ext_check | `test_example_domain_url_is_not_org_specific` |
| 連携先の知識（`connector`）には、作ったプロジェクトの要件 ID（`RQ-…`）や整合確認の経緯を写さない（isdd-extension「入れないもの」） | isdd_ext_check | `test_connector_with_project_trace_fails` |
| 種類ごとの見出しが 1 つでも無ければエラー | isdd_ext_check | `test_missing_heading_fails` |
| `connector` では、「出典と確認日」以外の各節に「確認: 」の行が要る（確かめたことと未確認を節ごとに分ける） | isdd_ext_check | `test_connector_section_without_confirmation_line_fails` |
| フォルダ名は `isdd-ext-` で始め、`name` と同じにする | isdd_ext_check | `test_name_and_prefix_rules` |
| `connector` には `metadata.system`、どちらにも `metadata.version` が要る | isdd_ext_check | `test_declaration_rules` |
| description は 1024 バイト以内 | isdd_ext_check | `test_description_over_1024_bytes_fails` |
| 接続情報の値を追加スキルのどのファイルにも書かない（`--env` の値と突き合わせる。短い値は見ない。出力に値を写さない） | isdd_ext_check | `test_env_value_in_any_file_fails_and_short_values_are_ignored` |
| 組織に固有の値（IP アドレス、URL、利用者のフォルダのパス）は警告し、公開する場合（`--public`）はエラー。「出典と確認日」の節の URL は対象外 | isdd_ext_check | `test_org_specific_values_warn_and_fail_only_when_public`、`test_url_in_source_section_is_allowed` |

## 設定値（extension-rules.md「設定値」）

| 規則 | スクリプト | テスト |
|---|---|---|
| 追加スキルが無ければ本体の既定値だけを出し、作業の決まりに共通の設定は出さない | isdd_settings | `test_defaults_without_any_settings` |
| 既定のブランチ（`pr.target`、無ければリモートの既定、分からなければ `main` と `master`）に `docs/active_issue` があればエラー。issue のブランチにあるときはエラーにしない（extension-rules.md「使い方: 作業の決まり」） | isdd_settings | `test_active_issue_left_on_default_branch_is_an_error`、`test_active_issue_on_issue_branch_is_not_an_error`、`test_active_issue_uses_pr_target_as_default_branch` |
| 値は プロジェクトの設定ファイル → 設定スキルの鎖の下の段 → 上の段 → 既定値 の順に探す。段の数は決めない | isdd_settings | `test_project_overrides_department_overrides_company`、`test_three_levels` |
| 作業の決まりは、共通の設定の既定値をそのサービス用に変えられる | isdd_settings | `test_workflow_default_override_by_service` |
| 上の段で固定した値を、下の段やプロジェクトで別の値にするとエラー。同じ値なら通す | isdd_settings | `test_fixed_value_cannot_be_changed_below`、`test_fixed_value_cannot_be_changed_by_project`、`test_same_value_as_fixed_is_allowed` |
| 鎖が 2 本以上あるときは `org` が必須。`org` で選ぶと、選ばなかった設定スキルを「使わない」に出す | isdd_settings | `test_two_departments_need_org` |
| 親が入っていない、親がめぐる、`org` が入っていない設定スキルを指すとエラー | isdd_settings | `test_missing_parent_and_cycle`、`test_org_must_name_installed_settings` |
| 決められていない設定名、選べない値、URL でない URL の値はエラー | isdd_settings | `test_unknown_setting_name_is_error`、`test_invalid_value_is_error`、`test_url_type_is_checked` |
| `operations.runbook_template` は任意の自由な文字列で、値が無ければ表にも「未設定（必須）」にも出さない。消した設定 `operations.execute` は、決められていない設定名としてエラー（extension-rules.md「isdd 本体が決める設定」） | isdd_settings | `test_operations_runbook_template_is_optional_free_text`、`test_operations_execute_is_not_a_setting` |
| 省いてよい節「運用の情報の取り方」「運用の DB の設定」は環境情報の追加スキルにだけ、「運用の調査のときにすること」は作業の決まりの追加スキルにだけ置ける。置ける種類にあれば検査を通す（extension-rules.md「使い方: 環境情報」「使い方: 作業の決まり」） | isdd_ext_check | `test_optional_operations_heading_in_environment_passes`、`test_operations_heading_in_workflow_passes`、`test_operations_headings_only_in_their_kind` |
| 「運用の DB の設定」の節は、`` ` `` で囲んだ `.json` のファイルを示し、そのファイルが追加スキルのフォルダの中にあって `{"<製品の名前>": {…}}` の形で読める。無い、フォルダの外、形が違う、ファイルを示していない、はエラー（extension-rules.md「使い方: 環境情報」） | isdd_ext_check | `test_operations_db_profile_section_names_a_json_in_the_folder` |
| 使う作業の決まりの必須の設定値が無ければ「未設定（必須）」に出す。作業の決まりが 2 つ以上で決まらないときは `workflow` だけを聞く。`git remote` の接続先で決まるならそれを使う | isdd_settings | `test_required_value_of_active_workflow_is_missing`、`test_two_workflows_need_choice`、`test_workflow_from_git_remote` |
| 用語集は、プロジェクト → 下の段 → 上の段の順に先の説明を使う | isdd_settings | `test_glossary_project_first_then_lower_level` |
| `--set` は理由を必須にし、ファイルが無ければ作り、同じ設定名の行を置き換える。決められていない設定名と固定された値は書かない。`--unset` で消す | isdd_settings | `test_set_creates_file_and_replaces_row`、`test_set_requires_reason_and_known_name`、`test_set_refuses_fixed_value`、`test_unset_removes_row` |
| `--schema` は本体と追加スキルの設定名を出す。リポジトリの見本はエラー無しで値が決まる | isdd_settings | `test_schema_lists_body_and_extension_settings`、`test_repository_samples_resolve_without_errors` |
| サブエージェントのモデルの等級（`model.*`）は既定値が `本体と同じ`、選べる値は `上位`・`標準`・`軽量`。組織で決めて固定できる。`本体と同じ` の行は表に出さず（`--schema` には出す）、それ以外があれば報告の指示を出す | isdd_settings | `test_model_settings_default_to_same_as_main`、`test_model_tier_chosen_by_org_and_reported`、`test_model_tier_value_must_be_a_tier` |
| `environment` の追加スキルの「## モデルの等級」の表（エージェント / 上位 / 標準 / 軽量）を、等級の読み替えの表として出す。列が足りなければエラー | isdd_settings | `test_model_tier_table_from_environment_extension` |
| 「## モデルの等級」は `environment` にだけ置き、列は エージェント / 上位 / 標準 / 軽量 | isdd_ext_check | `test_model_tier_table_only_in_environment_with_tier_columns` |
| フックは、git がフックを探す場所（`git rev-parse --git-path hooks`）に置く。worktree では共有の場所に入る。プロジェクトのルートがリポジトリのサブフォルダなら最上位からのパスで呼び、同じリポジトリの複数のプロジェクトの呼び出しを並べる。`core.hooksPath` があるときは書き込まず、そこのフックに呼び出しがあるかを確かめて報告する。isdd 以外のフックが既にあるときは置かずに報告する | isdd_setup、dependency_checker（`--guard` はカレントディレクトリからのパスで前の版を読む） | `test_hooks_path_setting_skips_install_and_reports_the_place`、`test_hooks_path_setting_reports_a_call_already_added`、`test_worktree_installs_into_the_shared_hooks_dir`、`test_project_below_repository_top_is_checked_on_commit`、`test_two_projects_in_one_repository_are_both_called`、`test_old_form_hook_is_rewritten_once`、`test_existing_foreign_hook_is_kept`、`test_without_git_reports_skip` |
| 作業の決まりがあるときだけ `commit-msg` フックを作る。番号の書き方は `--commit-ref` か設定値 `commit.ref`。番号の無いメッセージを拒否し、マージは通す | isdd_setup | `test_no_workflow_no_commit_msg_hook`、`test_commit_msg_hook_rejects_message_without_issue`、`test_commit_ref_from_workflow_settings` |

## 運用の調査と手順書（isdd-operations の SKILL.md「守ること」「サーバーを調べる」「DB を調べる」「手順書を作る」、ops-runbook.md）

テストは、ssh を代役のコマンドに、DB を Python に付属の SQLite と代役に置き換えて回す。SQLAlchemy が無い環境では、DB につなぐテスト（`WithSqlite`）を飛ばす。表の「テスト」は、`tests/test_ops_collect.py`・`tests/test_ops_db.py`・`tests/test_ops_runbook.py` のクラスの名前。

| 規則 | スクリプト | テスト |
|---|---|---|
| 接続先・コンテナ・ログのファイルは登録済みのものだけを受け付け、ssh のオプションに見える名前、任意のコマンド、範囲の外の引数を、サーバーにつながずに断る。登録のファイルの形の誤りを 1 件ずつ出す | ops_collect | `RefuseTest`、`CheckTargetsTest` |
| ssh は BatchMode と時間の上限を付けて呼び、調査の文を標準入力に流す。どの調査の文も読むだけで、`du` と `find` を使わない。サーバーにコマンドが無い調査は、その部分だけ「取れない」と記録に書いて続ける | ops_collect | `SshCallTest`、`SarTest`、`TimeoutTest` |
| 記録の先頭に、取った時刻・接続先と環境・調査の名前・実行した文を入れる。秘密の値らしい文字列とメールアドレスを伏せ、行数とバイト数の上限で切る。標準出力にはログの中身を出さない | ops_collect | `RecordTest` |
| `--metrics` は、成功した `disk` と `snapshot` のときだけ使用率の履歴に行を足す。`trend` は、点が足りない・期間が短いときは「見積もれない」と出し、足りるときは 100% に達する日を出す | ops_collect | `MetricsTest` |
| SQL の文字の検査: 2 つ以上の文、SELECT か WITH で始まらない文、`INTO`、行のロック、WITH の中の書き換え、コメント、製品ごとの通さない書き方を落とし、引用符の中の語では落とさない | ops_db | `TextInspection` |
| 製品ごとの設定は 3 製品と SQLite で同じ項目を持ち、実行計画を取る文は SQL を実行しない。`--profile` は本体に無い製品を足せるが、本体にある製品は置き換えられない | ops_db | `Profiles`、`CommandsWithoutDatabase` |
| DB の接続先は登録済みのものだけ。上限は既定値を持ち、接続先ごとに変えられる | ops_db | `Registry`、`CommandsWithoutDatabase` |
| ひな形は、空白と値が違っても同じ番号で登録する。新しいひな形には目的と読む表が要る。目的か読む表が変わると未承認に戻す。承認は誰がいつを 1 回だけ書き、未承認のひな形と無い番号は実行しない | ops_db | `Registry`、`CommandsWithoutDatabase` |
| 実行のたびに実際の値で見積もりを取り直し、上限を超えたら実行しない。値は SQL に埋め込まず値渡しにする。受け取る行数を上限で打ち切る。接続を読むだけにする。時間の上限で打ち切られたひな形は承認を外す。状態を見る SQL は承認なしに実行できる。SQLite で読む行数が分からない表は、0 行でなく「見積もれない」と絞る前の行数を出す | ops_db | `WithSqlite` |
| SQLAlchemy が無いときは、入れ方を出して終了コード 2 で終わる | ops_db | `CommandsWithoutDatabase`（`test_missing_sqlalchemy_prints_how_to_install_and_exits_2`） |
| 手順のデータの検査: 変更の次が確認でない、確認の期待する結果が空、目的か効果が空・複数行・上限を超える・コマンドと同じ、コマンドに改行がある、変数の名前が Excel の名前に使えない・一覧に無い・重なる、秘密の値らしい変数、切り戻しの最後が確認でない、式が 8,000 字を超える、で止まる。止まったときはファイルを作らない | ops_runbook | `CheckTest` |
| `build` は、3 枚のシート（表紙、環境情報、手順書）を持つ xlsx を作る。環境情報のシートに切り替えのセルと名前を置き、コマンドは式で組み立てる。説明は目的と効果の 2 行で、何も変えない手順に「何も変えません。」を付ける。切り戻しの範囲を大項目ごとに結合し、進む側と戻す側の色を分ける。既にあるファイルを上書きしない | ops_runbook | `BuildTest` |
| テンプレートの約束事（3 枚のシート、見出しの行、見本の行、切り替えのセル）を確かめる。列の順番が違うテンプレートには見出しで書き込む。マクロ入りと Excel の「テーブル」機能は使えないと出して止まる | ops_runbook | `TemplateTest` |
| `next` は、実行記録か時刻が空の行があれば止まる（切り戻しの側は `--require-rollback` のときだけ必須）。人が Excel の上で直した所を一覧で出して止まり、`--apply-edits` で変数に戻せる直しを `runbook.json` に取り込む。新しいファイルは環境を切り替え、実行記録を空にし、表紙に前の回の時間を書く。実行済みのファイルは変えない | ops_runbook | `NextTest` |
| `read` は、実行済みの手順書（実行記録を含む）を JSON で出す | ops_runbook | `ReadTest` |
| 報告（`report.md`）は、ひな形の見出しの名前と順番のまま書く。ひな形の行が残る、表に行が無い、isdd-spec へ渡す行に依頼文が無い、手順のデータがあるのに Excel が無い、手順書のリンクが無い、で止める。合っていれば、最後の応答にそのまま出す文を出す（isdd-operations の SKILL.md「記録と最終報告」） | ops_report | `test_ops_report.py` の `ReportTest` |

## 実物の tree-sitter での確かめ

単体テストは代役のパッケージで回すので、tree-sitter の本体か言語のパッケージの呼び出し方が変わっても落ちない。`source_scanner.py` の tree-sitter の処理を変えたときと、固定する版を上げるときは、次を手で回す（uv が要る。Lua の関数 `add` が対応表の行と合い、`extra` が未登録の警告に出れば合っている）。

```bash
d=$(mktemp -d) && cd "$d" && mkdir -p src docs scripts/isdd
printf 'local M = {}\nfunction M.add(a, b)\n  return a + b\nend\nfunction extra() end\nreturn M\n' > src/calc.lua
printf '## 5. クラス設計\n\n| DS-ID | 名前 |\n|---|---|\n| `DS-FN-ADD` | add |\n' > docs/detail_design.md
printf '| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-FN-ADD` | `src/calc.lua::add` | 関数 |\n' > docs/trace_map.md
echo '{"tree_sitter":"0.27.0","languages":{".lua":{"package":"tree-sitter-lua","version":"0.5.0","module":"tree_sitter_lua"}}}' > scripts/isdd/tree_sitter.json
uv run -q --python 3.12 --with tree-sitter==0.27.0 --with tree-sitter-lua==0.5.0 python <リポジトリ>/shared/scripts/trace_map_checker.py docs/detail_design.md docs/trace_map.md src
```

## 利用マニュアル（docs/manual.md、README「マニュアルの更新」）

マニュアルは規則文書ではないが、スキルと規則文書の内容を利用者向けに書き直したものなので、遅れを形で確かめる。

| 規則 | 確かめる対象 | テスト |
|---|---|---|
| マニュアルの先頭の版の行は、スキルの `metadata.version` と同じ | docs/manual.md | `test_version_matches_the_skills` |
| `skills/` のスキルは、すべてマニュアルに名前が出る | docs/manual.md | `test_every_skill_is_explained` |
| isdd 本体が決める設定（`isdd_settings.py` の `BODY_SETTINGS`）の名前・選べる値・既定値は、すべてマニュアルに出る | docs/manual.md | `test_every_setting_and_choice_is_explained` |
| マニュアルが引用する応答の見出し・決まった返事の文・ファイル名（`QUOTED` の表）は、出どころの文書に今もある | docs/manual.md と出どころの文書 | `test_quoted_phrases_still_exist_in_their_sources` |
| マニュアルのリンク先と、リポジトリの中のパスは実在する | docs/manual.md | `test_links_and_paths_exist` |
| 図は mermaid の `flowchart` か `sequenceDiagram` で書き、箱の中の改行に `\n` を使わない | docs/manual.md | `test_diagrams_are_mermaid_of_known_kinds` |

## 要件の範囲、点検の差分、行範囲の索引、運用の点検の基準（2026-12-25）

| 規則 | スクリプト | テスト |
|---|---|---|
| 点検の 1 本目と差分の確かめに、要件に書くものと書かないもの（spec-requirements.md「設計へ回す事項」の表と同じ中身）があり、作り方を指摘させない | rq_integrity_checker | `test_review_prompts_keep_how_to_build_out_of_requirements` |
| 点検の 1 本目と差分の確かめで、高の指摘は案の表で聞かせ、正しい側が 1 つに決まる食い違いは聞かずに直させ、未承認の行の是非は 4 本目に任せる | rq_integrity_checker | `test_review_prompts_keep_how_to_build_out_of_requirements` |
| 直したあとは、点検を始める前の写しから変わった所と、それに関わる行だけを確かめる | rq_integrity_checker | `test_review_diff_lists_changes_and_related_lines` |
| 利用者が読む `review_prompts.md`（貼る 1 行と、報告の読み方）と、エージェントが読む `review_instructions.md`（貼った文が指す指示の節）を分け、互いの文を混ぜない。指示のコマンドを実行すると、差分の一覧が依頼文と同じフォルダにできる | rq_integrity_checker | `test_review_prompts_are_written_to_a_file_while_unchecked`、`test_review_prompts_file_location` |
| 点検の 2〜4 本目の質問は、推奨付きの案の表で聞かせる。2 と 3 は、要件を増やさない案を推奨させ、案に無いことを言葉で書けることも添えさせる | rq_integrity_checker | `test_review_questions_are_asked_with_options` |
| 点検で利用者が答えたとおりの行は承認済みにして 4 本目で聞き直さず、エージェントが補った行は未承認のままにする。重さは聞かずに直し、「中」と「低」の行も決めた内容を書かせる（requirements-chapters.md の 1-2） | rq_integrity_checker | `test_review_questions_are_asked_with_options` |
| 非機能要件の測り方が空なら警告する。列の無い以前の版の文書は警告しない（requirements-chapters.md の 5 章） | rq_integrity_checker | `test_non_functional_requirement_without_measure_is_a_warning` |
| 変更要件定義書は、ファイル名 `change_requirements.md` か、要件 ID の行の [追加]・[削除] の区分で見分ける。画面イメージと操作の文にある「[削除]」のボタンは区分と読まない | rq_integrity_checker | `test_button_labels_do_not_make_a_change_document`、`test_change_file_name_makes_a_change_document` |
| 受け入れ判定は、変更文書を、ファイル名か ID の行の [追加]・[削除] の区分で見分ける。正本のシナリオの文と、変更文書の [追加] の行の文にある「[削除]」のボタンで、シナリオと要件を検査から外さない | acceptance_checker | `test_button_labels_are_not_change_marks` |
| 点検の 1 本目で、設計へ回す事項の表（`design_carryover.md`）の、回答か要件定義書と食い違う行を指摘させる。書き起こした要件定義書には入れない | rq_integrity_checker | `test_review_prompts_keep_how_to_build_out_of_requirements` |
| 要件の文の曖昧な語を警告する。終了コードは変えない | rq_integrity_checker | `test_vague_words_are_a_warning` |
| [削除] する要件に対応する既存の設計は、変更設計書に書く（spec-design.md の 6） | rq_ds_link_checker | `test_design_of_deleted_requirement_must_be_in_change_design` |
| 見出しと ID から行の範囲を出し、ファイルに保存しない。進行中の変更の文書も読む | doc_index | `tests/test_doc_index.py` |
| ほかのブランチを取り込むコミットは、両側の正式な規則の変更を合わせた結果なら通り、どちらにも無い書き換え・相手の変更の取り消し・同じ規則の違う変更は止まる。同じコミットで変更設計書を足せば通る（trace-map-rules.md「依存の規則」） | dependency_checker（`--guard`） | `tests/test_git_hooks.py` の `RuleGuardTest` |
| コミット前の検査はコミットに入る中身を調べ、衝突の無いマージでも動く。isdd を入れる前のブランチは通し、検査のファイルだけを消したコミットは止める。検査はプロジェクトにファイルを残さない | isdd_setup、git_check、isdd_targets | `tests/test_git_hooks.py` の `ContentTest`（サブフォルダのプロジェクトは `ContentInSubfolderTest`） |
| issue 番号は、マージと取り消しには求めず、「Merge」で始まるだけの文には求める。`commit -v` の差分は読まない | isdd_setup（commit-msg） | `tests/test_git_hooks.py` の `CommitMessageTest` |
| push の前に、登録の無い規則の書き換えと、ブランチの先頭の `check.sh` のエラーを止める。正式な変更は、どの取り込み方でも通る。複数のプロジェクトの全部を調べる | git_check、isdd_setup（pre-push） | `tests/test_git_hooks.py` の `PushTest`、`TwoProjectsPushTest` |
| 並行する変更との突き合わせは、サブフォルダのプロジェクトでも同じ結果になる | parallel_change_checker | `test_project_in_a_subfolder_gets_the_same_result` |
| 「分かったこと」の行ごとに基準を書く。無ければ「基準が無い」と書く（ops-periodic.md の 1） | ops_report | `test_found_facts_need_the_basis` |

## 要件を確かめるテストの段階（2026-12-26）

| 規則 | スクリプト | テスト |
|---|---|---|
| 設計書 8-2 で単体・結合にした `DS-TS` は、`lower_commands` で流した結果で判定し、E2E と合わせて全部合格のときだけ「実装済み」にする。確かめた段階を表と最終報告に出す（trace-map-rules.md「受け入れ判定」） | acceptance_checker、e2e_run | `test_unit_result_counts_for_the_requirement`、`test_unit_failure_makes_the_requirement_fail` |
| 単体・結合の古い結果、飛ばしたテスト、結果の無いテスト、記録と違う XML、失敗の無い異常終了を合格にしない。対応表に無い単体テストの失敗も出す | 同上 | `test_test_stages.py` の `AcceptanceTest`、`RerunTest` |
| ソース、単体・結合テストのフォルダ、依存とビルドの設定ファイルのどれかが変わったら、単体・結合テストを全部、E2E の前に流す。落ちたら E2E は流さない。E2E だけの変更では流さない（trace-map-rules.md「流し直すテストの決め方」） | e2e_run、e2e_state | `RerunTest`、`test_unit_failure_makes_the_requirement_fail` |
| 「確かめる段階」の列の無い設計書では、判定が変わらない | acceptance_checker | `test_design_without_the_column_is_judged_as_before` |
| 段階とテストの置き場所が合わなければ止める。単体・結合の行は、ソースと E2E の外のテストも指せる（trace-map-rules.md） | acceptance_checker、trace_map_checker | `test_stage_and_place_must_agree`、`TraceMapTest` |
| `RQ-TS` ごとに E2E の `DS-TS` が 1 つ以上ある。段階の値は 3 つのどれかで、単体・結合は「毎回」。変更設計書は正本に重ねて見る（design-chapters.md 8-2） | rq_ds_link_checker、acceptance_checker | `LinkCheckerTest`、`test_scenario_without_e2e_fails` |
| 対応表の単体テストの行が設計書 8-2 の表に無いとき、足りない行の名前と直し方を出す | trace_map_checker | `test_missing_stage_row_is_named` |
| コミットの検査の一時フォルダでも、単体・結合テストのデータのファイルを中身で比べる | git_check | `test_check_reads_the_data_of_unit_tests` |

## プログラム言語ではないファイルの、ファイル単位の対応表（2026-12-27、trace-map-rules.md「載せる粒度」「流し直すテストの決め方」、design-chapters.md 第 7 章）

| 規則 | チェッカー | テスト |
|---|---|---|
| 設計書第 7 章の範囲（`targets.json` の `files`）のファイルを、`DS-MD` とファイルパスの行で載せる。範囲の外のファイルは見ない。中身は読まない | trace_map_checker | `test_file_in_range_passes_strict_and_files_outside_are_ignored`、`test_only_ds_md_with_path_can_point_to_the_file`、`test_binary_file_does_not_break_the_check` |
| 範囲のファイルが対応表に無い、または範囲に当たるファイルが無ければ警告（`--strict` で不合格） | trace_map_checker | `test_unregistered_file_in_range_warns_and_fails_only_in_strict`、`test_glob_without_files_warns` |
| 範囲にプログラム言語のファイルがある、行が指すファイルが無い、行が範囲の外を指すときはエラー | trace_map_checker | `test_program_file_in_range_is_error`、`test_missing_file_is_error`、`test_file_outside_range_is_error_with_reason` |
| 範囲を書いていないプロジェクトの結果は変わらない | trace_map_checker | `test_without_range_the_result_is_as_before` |
| 範囲のファイルが変わったら、宣言があれば宣言したテストだけ、無ければ全部を要再実行にする | e2e_state、e2e_run、acceptance_checker | `test_file_targets_rerun_declared_tests_or_all` |
| ソースが無く範囲だけの製品でも検査が動く。`--files` を渡さない再実行は値を変えず、空の文字列で空にする | isdd_setup、isdd_targets、trace_map_checker | `test_file_range_without_source`、`test_product_without_programs` |
| コミットに入る中身の検査も、範囲のファイルの中身を取り出す | git_check | `test_file_range_is_read` |
