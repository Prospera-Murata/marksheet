document.addEventListener('DOMContentLoaded', () => {
    // State
    let selectedFiles = [];
    let currentResults = [];
    let pendingModelMode = 'add';
    let pendingTargetPattern = '';

    // Model Answer Elements
    const addModelBtn = document.getElementById('add-model-btn');
    const resetModelBtn = document.getElementById('reset-model-btn');
    const modelFileInput = document.getElementById('model-file-input');
    const modelStatusText = document.getElementById('model-status-text');
    const modelPatternName = document.getElementById('model-pattern-name');
    const modelStatusIcon = document.getElementById('model-status-icon');
    const modelPatternList = document.getElementById('model-pattern-list');

    // Grading Elements
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const gradeBtn = document.getElementById('grade-btn');
    const resetBtn = document.getElementById('reset-btn');
    const resultsArea = document.getElementById('results-area');
    const resultsBody = document.getElementById('results-body');
    const countDisplay = document.getElementById('count-processed');
    const scoreDisplay = document.getElementById('avg-score');
    const downloadCsvBtn = document.getElementById('download-csv-btn');
    const pointSelect = document.getElementById('point-per-question');
    const batchPrintBtn = document.getElementById('batch-print-btn');
    const gradeErrorsBox = document.getElementById('grade-errors-box');

    // History & App Control Elements
    const showHistoryBtn = document.getElementById('show-history-btn');
    const closeHistoryBtn = document.getElementById('close-history-btn');
    const closeHistoryX = document.getElementById('close-history-x');
    const historyModal = document.getElementById('history-modal');
    const historyList = document.getElementById('history-list');
    const shutdownBtn = document.getElementById('shutdown-btn');

    function escapeHtml(str) {
        return String(str ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    // Check Status on Load
    checkModelStatus();

    // Model Registration Events
    function triggerModelUpload(mode, targetPattern = '') {
        pendingModelMode = mode;
        pendingTargetPattern = targetPattern;
        modelFileInput.click();
    }

    if (addModelBtn) {
        addModelBtn.addEventListener('click', () => triggerModelUpload('add'));
    }

    // Reset All Model Answers Event
    if (resetModelBtn) {
        resetModelBtn.addEventListener('click', async () => {
            if (!confirm("登録済みの模範解答をすべて削除してもよろしいですか？")) return;

            try {
                const res = await fetch('/api/reset_answer', { method: 'POST' });
                if (res.ok) {
                    alert('すべての模範解答を削除しました');
                    checkModelStatus();
                } else {
                    alert('削除に失敗しました');
                }
            } catch (err) {
                console.error(err);
                alert('エラーが発生しました');
            }
        });
    }

    modelFileInput.addEventListener('change', async (e) => {
        if (e.target.files.length === 0) return;

        const file = e.target.files[0];
        const mode = pendingModelMode;
        const targetPattern = pendingTargetPattern;
        const formData = new FormData();
        formData.append('file', file);
        formData.append('mode', mode);
        if (mode === 'overwrite_pattern' && targetPattern) {
            formData.append('target_pattern', targetPattern);
        }

        if (addModelBtn) {
            addModelBtn.disabled = true;
            addModelBtn.textContent = mode === 'overwrite_pattern' ? '上書き中...' : '登録中...';
        }

        try {
            const res = await fetch('/api/register_answer', {
                method: 'POST',
                body: formData
            });
            const data = await res.json();

            if (res.ok) {
                let msg;
                if (mode === 'overwrite_pattern') {
                    msg = `上書き完了: パターン '${data.pattern}' を更新しました (${data.count}問)`;
                    if (data.detected_pattern && data.detected_pattern !== data.pattern) {
                        msg += `\n※用紙のマーク検出: '${data.detected_pattern}'`;
                    }
                } else if (data.overwrote_same_pattern) {
                    msg = `更新完了: 既存のパターン '${data.pattern}' を更新しました (${data.count}問)`;
                } else {
                    msg = `登録完了: パターン '${data.pattern}' (${data.count}問 / 計${data.total_patterns}パターン)`;
                }
                alert(msg);
                checkModelStatus();
                if (data.visual_feedback) {
                    openImageInNewTab(`模範解答プレビュー（パターン ${data.pattern}）`, data.visual_feedback);
                }
            } else {
                alert(`エラー: ${data.error}`);
            }
        } catch (err) {
            console.error(err);
            alert("登録中にエラーが発生しました");
        } finally {
            if (addModelBtn) {
                addModelBtn.textContent = '登録';
                addModelBtn.disabled = false;
            }
            pendingTargetPattern = '';
            modelFileInput.value = '';
        }
    });

    // New Window Image Viewer
    function openImageInNewTab(title, imgSrc) {
        const win = window.open();
        if (win) {
            win.document.open();
            win.document.write(`
                <!DOCTYPE html>
                <html lang="ja">
                <head>
                    <meta charset="UTF-8">
                    <meta name="viewport" content="width=device-width, initial-scale=1.0">
                    <title>${escapeHtml(title)}</title>
                    <style>
                        body {
                            margin: 0;
                            background-color: #1a1a1a;
                            display: flex;
                            justify-content: center;
                            align-items: flex-start;
                            min-height: 100vh;
                            padding: 20px;
                            box-sizing: border-box;
                        }
                        img {
                            max-width: 100%;
                            height: auto;
                            box-shadow: 0 4px 12px rgba(0,0,0,0.5);
                            background-color: white;
                        }
                    </style>
                </head>
                <body>
                    <img src="${escapeHtml(imgSrc)}" alt="${escapeHtml(title)}">
                </body>
                </html>
            `);
            win.document.close();
        } else {
            alert("ポップアップがブロックされました。ブラウザの設定を確認してください。");
        }
    }

    async function checkModelStatus() {
        try {
            const res = await fetch('/api/status');
            const data = await res.json();
            const patternsInfo = Array.isArray(data.patterns_info) ? data.patterns_info : [];
            const patternCount = patternsInfo.length || (data.patterns ? data.patterns.length : 0);

            if (data.model_answer_registered) {
                modelStatusText.textContent = `模範解答登録済み（${patternCount}パターン）`;
                modelStatusIcon.textContent = "✅";
                modelPatternName.textContent = "別のパターンを登録する場合は「登録」、各パターンの差し替えは一覧の「上書き」を使います";

                if (resetModelBtn) resetModelBtn.style.display = "inline-flex";

                if (modelPatternList) {
                    modelPatternList.classList.remove('hidden');
                    modelPatternList.innerHTML = patternsInfo.map(info => `
                        <li class="model-pattern-item">
                            <span class="pattern-badge">パターン ${escapeHtml(info.pattern)}</span>
                            <span class="pattern-file">${escapeHtml(info.filename || '-')}</span>
                            <span class="pattern-count">${escapeHtml(info.count)}問</span>
                            <div class="pattern-item-actions">
                                ${info.visual_url
                                    ? `<button class="btn secondary small view-pattern-btn" data-pattern="${escapeHtml(info.pattern)}" data-url="${escapeHtml(info.visual_url)}">確認</button>`
                                    : ''}
                                <button class="btn secondary small overwrite-pattern-btn" data-pattern="${escapeHtml(info.pattern)}">上書き</button>
                                <button class="btn caution small delete-pattern-btn" data-pattern="${escapeHtml(info.pattern)}">削除</button>
                            </div>
                        </li>
                    `).join('');

                    modelPatternList.querySelectorAll('.view-pattern-btn').forEach(btn => {
                        btn.addEventListener('click', (e) => {
                            const pat = e.currentTarget.getAttribute('data-pattern');
                            const url = e.currentTarget.getAttribute('data-url');
                            openImageInNewTab(`模範解答（パターン ${pat}）`, `${url}?t=${Date.now()}`);
                        });
                    });

                    modelPatternList.querySelectorAll('.overwrite-pattern-btn').forEach(btn => {
                        btn.addEventListener('click', (e) => {
                            const pat = e.currentTarget.getAttribute('data-pattern');
                            triggerModelUpload('overwrite_pattern', pat);
                        });
                    });

                    modelPatternList.querySelectorAll('.delete-pattern-btn').forEach(btn => {
                        btn.addEventListener('click', async (e) => {
                            const pat = e.currentTarget.getAttribute('data-pattern');
                            if (!confirm(`パターン '${pat}' の模範解答を削除しますか？`)) return;
                            try {
                                const delRes = await fetch('/api/reset_answer', {
                                    method: 'POST',
                                    headers: { 'Content-Type': 'application/json' },
                                    body: JSON.stringify({ pattern: pat })
                                });
                                if (delRes.ok) {
                                    checkModelStatus();
                                } else {
                                    alert('削除に失敗しました');
                                }
                            } catch (err) {
                                console.error(err);
                                alert('エラーが発生しました');
                            }
                        });
                    });
                }
            } else {
                modelStatusText.textContent = "模範解答が登録されていません";
                modelStatusIcon.textContent = "⚠️";
                modelPatternName.textContent = "採点を行う前に「登録」から模範解答を登録してください";

                if (resetModelBtn) resetModelBtn.style.display = "none";
                if (modelPatternList) {
                    modelPatternList.classList.add('hidden');
                    modelPatternList.innerHTML = '';
                }
            }
        } catch (err) {
            console.error("Status check failed", err);
        }
    }

    // Drag & Drop Events (Grading)
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('dragover');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        handleFiles(e.dataTransfer.files);
    });

    dropZone.addEventListener('click', () => {
        fileInput.click();
    });

    fileInput.addEventListener('change', (e) => {
        handleFiles(e.target.files);
    });

    resetBtn.addEventListener('click', () => {
        selectedFiles = [];
        currentResults = [];
        resultsArea.classList.add('hidden');
        resultsBody.innerHTML = '';
        if (gradeErrorsBox) {
            gradeErrorsBox.classList.add('hidden');
            gradeErrorsBox.textContent = '';
        }
        dropZone.querySelector('h2').textContent = 'ここにファイルをドロップ';
        gradeBtn.disabled = true;
        fileInput.value = '';
    });

    function handleFiles(files) {
        if (files && files.length > 0) {
            selectedFiles = Array.from(files);
            dropZone.querySelector('h2').textContent = `${selectedFiles.length} ファイルを選択中`;
            gradeBtn.disabled = false;
        }
    }

    gradeBtn.addEventListener('click', async () => {
        if (selectedFiles.length === 0) return;

        gradeBtn.textContent = '処理中...';
        gradeBtn.disabled = true;
        resultsArea.classList.add('hidden');
        resultsBody.innerHTML = '';

        const formData = new FormData();
        selectedFiles.forEach(file => {
            formData.append('files', file);
        });

        try {
            const response = await fetch('/api/grade', {
                method: 'POST',
                body: formData
            });

            const data = await response.json();

            if (!response.ok || data.error) {
                alert(data.error || `サーバーエラーが発生しました (${response.status})`);
                return;
            }

            if (data.results) {
                currentResults = data.results;
                const errs = Array.isArray(data.errors) ? data.errors : [];
                renderResults(data.results, errs);
                let doneMsg = `採点が完了しました！\n処理枚数: ${data.results.length}枚`;
                if (errs.length > 0) {
                    doneMsg += `\n※読み取り失敗・スキップ: ${errs.length}件（画面上部の警告をご確認ください）`;
                }
                setTimeout(() => alert(doneMsg), 100);
            } else {
                alert('結果が返ってきませんでした');
            }
        } catch (error) {
            console.error('Error:', error);
            alert('エラーが発生しました');
        } finally {
            gradeBtn.textContent = '採点開始';
            gradeBtn.disabled = selectedFiles.length === 0;
        }
    });

    function csvCell(val) {
        const s = String(val ?? '');
        if (s.includes(',') || s.includes('"') || s.includes('\n')) {
            return `"${s.replace(/"/g, '""')}"`;
        }
        return s;
    }

    function getStatusInfo(res, studentId) {
        const reasons = [];
        if (studentId === '-' || studentId.includes('?')) reasons.push('学籍番号');
        if (!res.Pattern || res.Pattern === 'Default' || res.Pattern === '?') reasons.push('型');
        if (reasons.length > 0) {
            return { ok: false, text: `⚠ 要確認（${reasons.join('・')}）` };
        }
        return { ok: true, text: '✅ 完了' };
    }

    downloadCsvBtn.addEventListener('click', () => {
        if (currentResults.length === 0) return;

        const pointMode = pointSelect ? pointSelect.value : 'pct';
        const header = ["ファイル名", "学籍番号", "型", "得点(%)", "素点", "正解数", "問題数", "状態"];
        const rows = currentResults.map(r => {
            const sid = r.Detected_Data && r.Detected_Data.student_id && r.Detected_Data.student_id !== '??????'
                ? r.Detected_Data.student_id
                : '-';
            const ptScore = pointMode === 'pct' ? '' : r.Correct_Count * parseInt(pointMode, 10);
            const status = getStatusInfo(r, sid).text;
            return [r.Filename, sid, r.Pattern || '-', r.Score.toFixed(1), ptScore, r.Correct_Count, r.Total_Questions, status];
        });

        const csvContent = '\uFEFF' + [
            header.map(csvCell).join(","),
            ...rows.map(row => row.map(csvCell).join(","))
        ].join("\r\n");

        const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.setAttribute("href", url);
        link.setAttribute("download", "grading_results.csv");
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    });

    if (pointSelect) {
        pointSelect.addEventListener('change', () => {
            if (currentResults && currentResults.length > 0) {
                renderResults(currentResults);
            }
        });
    }

    function formatScore(res) {
        const pointMode = pointSelect ? pointSelect.value : 'pct';
        if (pointMode === 'pct') {
            return {
                value: res.Score,
                display: res.Score.toFixed(1),
                unit: '%',
                isPct: true,
                max: 100
            };
        }
        const pt = parseInt(pointMode, 10);
        const score = res.Correct_Count * pt;
        return {
            value: score,
            display: String(score),
            unit: '点',
            isPct: false,
            max: res.Total_Questions * pt
        };
    }

    function buildReportPageHtml(res, studentId) {
        const scoreInfo = formatScore(res);
        const hasWrongAnswers = res.Wrong_Answers && res.Wrong_Answers.length > 0;
        let wrongAnswersHtml = '';

        if (hasWrongAnswers) {
            const listItems = res.Wrong_Answers.map(wa => `
                <li><strong>問${escapeHtml(wa.question)}</strong>: 正解は『<span style="color: #16a34a;">${escapeHtml(wa.correct_ans)}</span>』ですが、あなたは『<span style="color: #dc2626;">${escapeHtml(wa.student_ans)}</span>』とマークしました。</li>
            `).join('');

            wrongAnswersHtml = `
                <div class="feedback-section">
                    <h3>❌ 誤答に関するフィードバック</h3>
                    <ul class="feedback-list">
                        ${listItems}
                    </ul>
                </div>
            `;
        } else {
            wrongAnswersHtml = `
                <div class="feedback-section">
                    <h3>🎉 全問正解です！</h3>
                    <p>素晴らしい結果です。この調子で頑張りましょう。</p>
                </div>
            `;
        }

        const imgHtml = res.visual_feedback
            ? `<img src="${escapeHtml(res.visual_feedback)}" class="print-img">`
            : '<p>画像データなし</p>';

        return `
            <div class="report-container">
                <div class="header">
                    <div>
                        <h1>採点結果レポート</h1>
                        <p style="margin: 5px 0 0 0; font-size: 18px;">学籍番号: <strong>${escapeHtml(studentId)}</strong></p>
                    </div>
                    <div class="score-box">
                        <p class="score-text">得点</p>
                        <p class="score-value">${scoreInfo.display} <span style="font-size: 18px;">${scoreInfo.unit}</span></p>
                    </div>
                </div>
                ${wrongAnswersHtml}
                <div class="img-container">
                    ${imgHtml}
                </div>
            </div>
        `;
    }

    if (batchPrintBtn) {
        batchPrintBtn.addEventListener('click', () => {
            if (currentResults.length === 0) return;

            const allPagesHtml = currentResults.map(res => {
                const studentId = res.Detected_Data && res.Detected_Data.student_id && res.Detected_Data.student_id !== '??????'
                    ? res.Detected_Data.student_id
                    : '-';
                return `<div class="page-break">${buildReportPageHtml(res, studentId)}</div>`;
            }).join('');

            const win = window.open();
            if (win) {
                win.document.open();
                win.document.write(`
                    <!DOCTYPE html>
                    <html lang="ja">
                    <head>
                        <meta charset="UTF-8">
                        <title>一括印刷レポート</title>
                        <style>
                            body { font-family: 'Noto Sans JP', sans-serif; color: #333; margin: 0; padding: 0; line-height: 1.6; }
                            .report-container { max-width: 800px; margin: 0 auto; padding: 20px; box-sizing: border-box; }
                            .header { border-bottom: 2px solid #2563eb; padding-bottom: 10px; margin-bottom: 20px; display: flex; justify-content: space-between; align-items: flex-end; }
                            .header h1 { margin: 0; font-size: 24px; color: #1e3a8a; }
                            .score-box { text-align: right; }
                            .score-text { font-size: 16px; color: #64748b; margin: 0; }
                            .score-value { font-size: 32px; font-weight: bold; color: #0f172a; margin: 0; }
                            .feedback-section { background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 20px; margin-bottom: 30px; }
                            .feedback-section h3 { margin-top: 0; color: #334155; border-bottom: 1px solid #cbd5e1; padding-bottom: 10px; }
                            .feedback-list { margin: 0; padding-left: 20px; }
                            .feedback-list li { margin-bottom: 8px; }
                            .img-container { text-align: center; }
                            .print-img { max-width: 100%; height: auto; max-height: 800px; border: 1px solid #ccc; }
                            .page-break { page-break-after: always; margin-bottom: 50px; }
                            .page-break:last-child { page-break-after: avoid; }
                            @media print {
                                body { -webkit-print-color-adjust: exact; }
                                .print-img { max-height: 900px; page-break-inside: avoid; }
                                .page-break { margin-bottom: 0; }
                            }
                        </style>
                    </head>
                    <body>
                        ${allPagesHtml}
                        <script>
                            window.onload = function() {
                                setTimeout(function() { window.print(); }, 1000);
                            };
                        <\/script>
                    </body>
                    </html>
                `);
                win.document.close();
            } else {
                alert("ポップアップがブロックされました。ブラウザの設定を確認してください。");
            }
        });
    }

    function renderResults(results, errors = []) {
        resultsArea.classList.remove('hidden');
        resultsBody.innerHTML = '';
        countDisplay.textContent = results.length;

        if (gradeErrorsBox) {
            if (errors && errors.length > 0) {
                gradeErrorsBox.classList.remove('hidden');
                gradeErrorsBox.innerHTML = `<strong>⚠ 読み取り失敗・スキップ: ${errors.length}件</strong><br>${errors.map(escapeHtml).join('<br>')}`;
            } else {
                gradeErrorsBox.classList.add('hidden');
                gradeErrorsBox.innerHTML = '';
            }
        }

        const pointMode = pointSelect ? pointSelect.value : 'pct';
        let totalScoreSum = 0;

        results.forEach(res => {
            const tr = document.createElement('tr');
            const scoreInfo = formatScore(res);
            totalScoreSum += scoreInfo.value;

            let scoreClass = 'score-mid';
            if (scoreInfo.isPct) {
                if (scoreInfo.value >= 80) scoreClass = 'score-high';
                if (scoreInfo.value < 50) scoreClass = 'score-low';
            } else {
                if (scoreInfo.max > 0 && scoreInfo.value >= scoreInfo.max * 0.8) scoreClass = 'score-high';
                if (scoreInfo.max > 0 && scoreInfo.value < scoreInfo.max * 0.5) scoreClass = 'score-low';
            }

            const studentId = res.Detected_Data && res.Detected_Data.student_id && res.Detected_Data.student_id !== '??????'
                ? res.Detected_Data.student_id
                : '-';
            const statusInfo = getStatusInfo(res, studentId);
            const hasWrongAnswers = res.Wrong_Answers && res.Wrong_Answers.length > 0;
            const wrongBtnHtml = hasWrongAnswers
                ? `<button class="btn secondary small toggle-wrong-btn" style="margin-left:4px;">誤答リスト</button>`
                : '';

            tr.innerHTML = `
                <td>${escapeHtml(res.Filename)}</td>
                <td><strong>${escapeHtml(studentId)}</strong></td>
                <td>${escapeHtml(res.Pattern || '-')}</td>
                <td class="${scoreClass}"><strong>${scoreInfo.display}${scoreInfo.unit}</strong></td>
                <td>${escapeHtml(res.Correct_Count)} / ${escapeHtml(res.Total_Questions)}</td>
                <td class="${statusInfo.ok ? '' : 'status-warn'}">${escapeHtml(statusInfo.text)}</td>
                <td>
                    <button class="btn secondary small view-details-btn">画像確認</button>
                    ${wrongBtnHtml}
                    <button class="btn primary small print-report-btn" style="margin-left:4px;">レポート印刷</button>
                </td>
            `;

            const btn = tr.querySelector('.view-details-btn');
            btn.addEventListener('click', () => {
                if (res.visual_feedback) {
                    openImageInNewTab(`採点結果: ${studentId !== '-' ? studentId : res.Filename}`, res.visual_feedback);
                } else {
                    alert('画像データがありません');
                }
            });

            const printBtn = tr.querySelector('.print-report-btn');
            if (printBtn) {
                printBtn.addEventListener('click', () => {
                    openPrintReport(res, studentId);
                });
            }

            const toggleBtn = tr.querySelector('.toggle-wrong-btn');
            if (toggleBtn) {
                toggleBtn.addEventListener('click', () => {
                    openPrintWrongAnswers(res, studentId);
                });
            }

            resultsBody.appendChild(tr);
        });

        const avg = results.length ? (totalScoreSum / results.length) : 0;
        if (pointMode === 'pct') {
            scoreDisplay.textContent = `${avg.toFixed(1)}%`;
        } else {
            scoreDisplay.textContent = `${avg.toFixed(1)}点`;
        }
    }

    function openPrintWrongAnswers(res, studentId) {
        if (!res.Wrong_Answers || res.Wrong_Answers.length === 0) {
            alert("この解答には誤答がありません。");
            return;
        }
        const tableRows = res.Wrong_Answers.map(wa => `
            <tr>
                <td style="text-align:center;">問${escapeHtml(wa.question)}</td>
                <td style="color:#16a34a; font-weight:bold; text-align:center;">${escapeHtml(wa.correct_ans)}</td>
                <td style="color:#dc2626; font-weight:bold; text-align:center;">${escapeHtml(wa.student_ans)}</td>
            </tr>
        `).join('');

        const win = window.open();
        if (win) {
            win.document.open();
            win.document.write(`
                <!DOCTYPE html>
                <html lang="ja">
                <head>
                    <meta charset="UTF-8">
                    <title>誤答リスト - ${escapeHtml(studentId)}</title>
                    <style>
                        body { font-family: 'Noto Sans JP', sans-serif; color: #333; margin: 0; padding: 20px; line-height: 1.6; }
                        .report-container { max-width: 600px; margin: 0 auto; }
                        h1 { font-size: 20px; color: #1e3a8a; border-bottom: 2px solid #2563eb; padding-bottom: 10px; }
                        table { width: 100%; border-collapse: collapse; margin-top: 20px; }
                        th, td { border: 1px solid #cbd5e1; padding: 12px 8px; }
                        th { background-color: #f1f5f9; color: #334155; }
                        @media print {
                            body { -webkit-print-color-adjust: exact; padding: 0; }
                        }
                    </style>
                </head>
                <body>
                    <div class="report-container">
                        <h1>誤答リスト (学籍番号: ${escapeHtml(studentId)})</h1>
                        <table>
                            <thead>
                                <tr>
                                    <th>問題番号</th>
                                    <th>正答</th>
                                    <th>あなたの回答</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${tableRows}
                            </tbody>
                        </table>
                    </div>
                    <script>
                        window.onload = function() {
                            setTimeout(function() { window.print(); }, 200);
                        };
                    <\/script>
                </body>
                </html>
            `);
            win.document.close();
        } else {
            alert("ポップアップがブロックされました。ブラウザの設定を確認してください。");
        }
    }

    function openPrintReport(res, studentId) {
        const win = window.open();
        if (win) {
            win.document.open();
            win.document.write(`
                <!DOCTYPE html>
                <html lang="ja">
                <head>
                    <meta charset="UTF-8">
                    <title>採点レポート - ${escapeHtml(studentId)}</title>
                    <style>
                        body { font-family: 'Noto Sans JP', sans-serif; color: #333; margin: 0; padding: 20px; line-height: 1.6; }
                        .report-container { max-width: 800px; margin: 0 auto; }
                        .header { border-bottom: 2px solid #2563eb; padding-bottom: 10px; margin-bottom: 20px; display: flex; justify-content: space-between; align-items: flex-end; }
                        .header h1 { margin: 0; font-size: 24px; color: #1e3a8a; }
                        .score-box { text-align: right; }
                        .score-text { font-size: 16px; color: #64748b; margin: 0; }
                        .score-value { font-size: 32px; font-weight: bold; color: #0f172a; margin: 0; }
                        .feedback-section { background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 20px; margin-bottom: 30px; }
                        .feedback-section h3 { margin-top: 0; color: #334155; border-bottom: 1px solid #cbd5e1; padding-bottom: 10px; }
                        .feedback-list { margin: 0; padding-left: 20px; }
                        .feedback-list li { margin-bottom: 8px; }
                        .img-container { text-align: center; }
                        .print-img { max-width: 100%; height: auto; max-height: 800px; border: 1px solid #ccc; }
                        @media print {
                            body { -webkit-print-color-adjust: exact; padding: 0; }
                            .print-img { max-height: 1000px; page-break-inside: avoid; }
                        }
                    </style>
                </head>
                <body>
                    ${buildReportPageHtml(res, studentId)}
                    <script>
                        window.onload = function() {
                            setTimeout(function() { window.print(); }, 500);
                        };
                    <\/script>
                </body>
                </html>
            `);
            win.document.close();
        } else {
            alert("ポップアップがブロックされました。ブラウザの設定を確認してください。");
        }
    }

    // History Modal Logic
    function closeHistoryModal() {
        if (historyModal) {
            historyModal.classList.add('hidden');
        }
    }

    if (showHistoryBtn && historyModal) {
        showHistoryBtn.addEventListener('click', async () => {
            historyModal.classList.remove('hidden');
            historyList.innerHTML = '<li>読み込み中...</li>';

            try {
                const res = await fetch('/api/history');
                const data = await res.json();

                if (data.history && data.history.length > 0) {
                    historyList.innerHTML = data.history.map(h => `
                        <li class="history-item">
                            <div>
                                <strong>${escapeHtml(h.date)}</strong><br>
                                <span class="history-meta">採点枚数: ${escapeHtml(h.count)}枚</span>
                            </div>
                            <button class="btn primary small load-history-btn" data-id="${escapeHtml(h.id)}">表示</button>
                        </li>
                    `).join('');

                    document.querySelectorAll('.load-history-btn').forEach(btn => {
                        btn.addEventListener('click', async (e) => {
                            const id = e.currentTarget.getAttribute('data-id');
                            await loadHistory(id);
                        });
                    });
                } else {
                    historyList.innerHTML = '<li class="history-empty">履歴がありません</li>';
                }
            } catch (err) {
                console.error(err);
                historyList.innerHTML = '<li class="history-error">履歴の取得に失敗しました</li>';
            }
        });
    }

    if (shutdownBtn) {
        shutdownBtn.addEventListener('click', async () => {
            if (!confirm('マークシート自動採点システムを終了しますか？')) return;
            try {
                await fetch('/api/shutdown', { method: 'POST' });
            } catch (err) {
                console.error(err);
            }
            document.body.innerHTML = `
                <div class="container" style="max-width: 520px; text-align: center; margin-top: 80px;">
                    <h1 style="font-size: 1.35rem; margin-bottom: 12px;">アプリを終了しました</h1>
                    <p style="color: #64748b; margin: 0;">このブラウザのタブを閉じてください。</p>
                </div>
            `;
        });
    }

    if (closeHistoryBtn) {
        closeHistoryBtn.addEventListener('click', closeHistoryModal);
    }
    if (closeHistoryX) {
        closeHistoryX.addEventListener('click', closeHistoryModal);
    }
    if (historyModal) {
        historyModal.addEventListener('click', (e) => {
            if (e.target === historyModal) closeHistoryModal();
        });
    }

    async function loadHistory(id) {
        try {
            const res = await fetch(`/api/history/${encodeURIComponent(id)}`);
            const data = await res.json();
            if (res.ok && data.results) {
                currentResults = data.results;
                renderResults(data.results);
                closeHistoryModal();
                alert(`過去の採点結果 (${data.date}) を読み込みました`);
            } else {
                alert(data.error || 'データの読み込みに失敗しました');
            }
        } catch (err) {
            console.error(err);
            alert('履歴の読み込みに失敗しました');
        }
    }
});
