document.addEventListener('DOMContentLoaded', () => {
    // Model Answer Elements
    const registerBtn = document.getElementById('register-btn');
    const resetModelBtn = document.getElementById('reset-model-btn');
    const modelFileInput = document.getElementById('model-file-input');
    const modelStatusText = document.getElementById('model-status-text');
    const modelPatternName = document.getElementById('model-pattern-name');
    const modelStatusIcon = document.getElementById('model-status-icon');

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

    // Modal Elements - Removed
    const viewModelBtn = document.getElementById('view-model-btn');

    // Check Status on Load
    checkModelStatus();

    // Model Registration Events
    registerBtn.addEventListener('click', () => {
        modelFileInput.click();
    });

    // Reset Model Event
    if (resetModelBtn) {
        resetModelBtn.addEventListener('click', async () => {
            if (!confirm("模範解答を削除してもよろしいですか？")) return;

            try {
                const res = await fetch('/api/reset_answer', { method: 'POST' });
                if (res.ok) {
                    alert('模範解答を削除しました');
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
        const formData = new FormData();
        formData.append('file', file);

        registerBtn.textContent = "登録中...";
        registerBtn.disabled = true;

        try {
            const res = await fetch('/api/register_answer', {
                method: 'POST',
                body: formData
            });
            const data = await res.json();

            if (res.ok) {
                alert(`登録完了: パターン '${data.pattern}' (${data.count}問)`);
                checkModelStatus();
                if (data.visual_feedback) {
                    openImageInNewTab("模範解答 登録結果プレビュー", data.visual_feedback);
                }
            } else {
                alert(`エラー: ${data.error}`);
            }
        } catch (err) {
            console.error(err);
            alert("登録中にエラーが発生しました");
        } finally {
            registerBtn.textContent = "登録・更新";
            registerBtn.disabled = false;
            modelFileInput.value = '';
        }
    });

    if (viewModelBtn) {
        viewModelBtn.addEventListener('click', () => {
            if (!window.currentModelVisualUrls || Object.keys(window.currentModelVisualUrls).length === 0) {
                window.open(`/static/model_answer.png?t=${new Date().getTime()}`, '_blank');
                return;
            }
            
            const win = window.open();
            if (win) {
                win.document.open();
                let imagesHtml = Object.entries(window.currentModelVisualUrls).map(([pat, url]) => 
                    `<h3>パターン: ${pat}</h3><img src="${url}?t=${new Date().getTime()}" style="max-width:100%; border:1px solid #ccc; margin-bottom:20px;">`
                ).join('');
                
                win.document.write(`
                    <!DOCTYPE html>
                    <html lang="ja">
                    <head>
                        <meta charset="UTF-8">
                        <title>登録済み模範解答</title>
                        <style>body { font-family: sans-serif; padding: 20px; }</style>
                    </head>
                    <body>
                        <h2>登録済み模範解答一覧</h2>
                        ${imagesHtml}
                    </body>
                    </html>
                `);
                win.document.close();
            } else {
                alert("ポップアップがブロックされました。");
            }
        });
    }

    // New Window Base64 Viewer
    function openImageInNewTab(title, base64Src) {
        const win = window.open();
        if (win) {
            win.document.open();
            win.document.write(`
                <!DOCTYPE html>
                <html lang="ja">
                <head>
                    <meta charset="UTF-8">
                    <meta name="viewport" content="width=device-width, initial-scale=1.0">
                    <title>${title}</title>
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
                    <img src="${base64Src}" alt="${title}">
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

            // Filename Display
            const filenameEl = document.getElementById('model-filename');
            if (filenameEl) {
                if (data.filename && data.filename !== "未登録") {
                    filenameEl.textContent = `選択中の正解データ: ${data.filename}`;
                } else {
                    filenameEl.textContent = "";
                }
            }

            if (data.model_answer_registered) {
                modelStatusText.textContent = "模範解答登録済み";
                modelStatusIcon.textContent = "✅";
                modelPatternName.textContent = `登録パターン: ${data.patterns.join(", ")}`;
                window.currentModelVisualUrls = data.visual_urls || {};

                // Show Reset/View Buttons
                if (resetModelBtn) resetModelBtn.style.display = "inline-block";
                if (viewModelBtn) viewModelBtn.style.display = "inline-block";
            } else {
                modelStatusText.textContent = "模範解答が登録されていません";
                modelStatusIcon.textContent = "⚠️";
                modelPatternName.textContent = "採点を行う前に登録してください";

                // Hide Reset/View Buttons
                if (resetModelBtn) resetModelBtn.style.display = "none";
                if (viewModelBtn) viewModelBtn.style.display = "none";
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

    // ... Rest of interactions ...
    fileInput.addEventListener('change', (e) => {
        handleFiles(e.target.files);
    });

    resetBtn.addEventListener('click', () => {
        selectedFiles = [];
        currentResults = [];
        resultsArea.classList.add('hidden');
        dropZone.querySelector('h2').textContent = 'ここにファイルをドロップ';
        gradeBtn.disabled = true;
        fileInput.value = '';
    });

    function handleFiles(files) {
        if (files.length > 0) {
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
        resultsBody.innerHTML = ''; // Clear previous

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

            if (data.error) {
                alert(data.error);
                return;
            }

            if (data.results) {
                currentResults = data.results;
                renderResults(data.results);
                setTimeout(() => alert(`採点が完了しました！\n処理枚数: 枚`), 100);
            } else {
                alert('結果が返ってきませんでした');
            }

        } catch (error) {
            console.error('Error:', error);
            alert('エラーが発生しました');
        } finally {
            gradeBtn.textContent = '採点開始';
            gradeBtn.disabled = false;
        }
    });

    downloadCsvBtn.addEventListener('click', () => {
        if (currentResults.length === 0) return;

        const header = ["Filename", "StudentID", "Pattern", "Score", "Correct", "Total"];
        const rows = currentResults.map(r => {
            const sid = r.Detected_Data && r.Detected_Data.student_id && r.Detected_Data.student_id !== '??????' ? r.Detected_Data.student_id : '-';
            return [r.Filename, sid, r.Pattern, r.Score, r.Correct_Count, r.Total_Questions];
        });

        const csvContent = [
            header.join(","),
            ...rows.map(row => row.join(","))
        ].join("\n");

        const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.setAttribute("href", url);
        link.setAttribute("download", "grading_results.csv");
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    });

    const pointSelect = document.getElementById('point-per-question');
    if (pointSelect) {
        pointSelect.addEventListener('change', () => {
            if (currentResults && currentResults.length > 0) {
                resultsBody.innerHTML = '';
                renderResults(currentResults);
            }
        });
    }

    const batchPrintBtn = document.getElementById('batch-print-btn');
    if (batchPrintBtn) {
        batchPrintBtn.addEventListener('click', () => {
            if (currentResults.length === 0) return;
            
            const pointMode = pointSelect ? pointSelect.value : 'pct';
            
            let allPagesHtml = currentResults.map(res => {
                const studentId = res.Detected_Data && res.Detected_Data.student_id && res.Detected_Data.student_id !== '??????' ? res.Detected_Data.student_id : '-';
                
                let displayScore = 0;
                let displayScoreText = "";
                if (pointMode === 'pct') {
                    displayScoreText = \\ <span style="font-size: 18px;">%</span>\;
                } else {
                    const pt = parseInt(pointMode);
                    displayScore = res.Correct_Count * pt;
                    displayScoreText = \\ <span style="font-size: 18px;">点</span>\;
                }

                const hasWrongAnswers = res.Wrong_Answers && res.Wrong_Answers.length > 0;
                let wrongAnswersHtml = '';
                
                if (hasWrongAnswers) {
                    const listItems = res.Wrong_Answers.map(wa => \
                        <li><strong>問\</strong>: 正解は『<span style="color: #16a34a;">\</span>』ですが、あなたは『<span style="color: #dc2626;">\</span>』とマークしました。</li>
                    \).join('');
                    
                    wrongAnswersHtml = \
                        <div class="feedback-section">
                            <h3>❌ 誤答に関するフィードバック</h3>
                            <ul class="feedback-list">
                                \
                            </ul>
                        </div>
                    \;
                } else {
                    wrongAnswersHtml = \
                        <div class="feedback-section">
                            <h3>🎉 全問正解です！</h3>
                            <p>素晴らしい結果です。この調子で頑張りましょう。</p>
                        </div>
                    \;
                }
                
                const imgSrc = res.visual_feedback ? \<img src="\" class="print-img">\ : '<p>画像データなし</p>';
                
                return \
                    <div class="page-break">
                        <div class="report-container">
                            <div class="header">
                                <div>
                                    <h1>採点結果レポート</h1>
                                    <p style="margin: 5px 0 0 0; font-size: 18px;">学籍番号: <strong>\</strong></p>
                                </div>
                                <div class="score-box">
                                    <p class="score-text">得点</p>
                                    <p class="score-value">\</p>
                                </div>
                            </div>
                            \
                            <div class="img-container">
                                \
                            </div>
                        </div>
                    </div>
                \;
            }).join('');

            const win = window.open();
            if (win) {
                win.document.open();
                win.document.write(\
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
                        \
                        <script>
                            window.onload = function() {
                                setTimeout(function() { window.print(); }, 1500);
                            };
                        </script>
                    </body>
                    </html>
                \);
                win.document.close();
            } else {
                alert("ポップアップがブロックされました。ブラウザの設定を確認してください。");
            }
        });
    }

    function renderResults(results) {
        resultsArea.classList.remove('hidden');
        countDisplay.textContent = results.length;

        const pointMode = pointSelect ? pointSelect.value : 'pct';
        let totalScoreSum = 0;

        results.forEach(res => {
            const tr = document.createElement('tr');

            let displayScore = 0;
            let displayScoreText = "";
            let isPct = false;

            if (pointMode === 'pct') {
                displayScore = res.Score;
                displayScoreText = \\%\;
                totalScoreSum += res.Score;
                isPct = true;
            } else {
                const pt = parseInt(pointMode);
                displayScore = res.Correct_Count * pt;
                displayScoreText = \\点\;
                totalScoreSum += displayScore;
            }

            let scoreClass = 'score-mid';
            if (isPct) {
                if (displayScore >= 80) scoreClass = 'score-high';
                if (displayScore < 50) scoreClass = 'score-low';
            } else {
                const maxScore = res.Total_Questions * parseInt(pointMode);
                if (displayScore >= maxScore * 0.8) scoreClass = 'score-high';
                if (displayScore < maxScore * 0.5) scoreClass = 'score-low';
            }

            const studentId = res.Detected_Data && res.Detected_Data.student_id && res.Detected_Data.student_id !== '??????' ? res.Detected_Data.student_id : '-';
            const hasWrongAnswers = res.Wrong_Answers && res.Wrong_Answers.length > 0;
            
            tr.innerHTML = \
                <td>\</td>
                <td><strong>\</strong></td>
                <td>\</td>
                <td class="\"><strong>\</strong></td>
                <td>\ / \</td>
                <td>✅ 完了</td>
                <td>
                    <button class="btn secondary small view-details-btn">画像確認</button>
                    \
                    <button class="btn primary small print-report-btn" style="margin-left:4px;">レポート印刷</button>
                </td>
            \;

            const btn = tr.querySelector('.view-details-btn');
            btn.addEventListener('click', () => {
                if (res.visual_feedback) {
                    openImageInNewTab(\採点結果: \\, res.visual_feedback);
                } else {
                    alert('画像データがありません');
                }
            });

            const printBtn = tr.querySelector('.print-report-btn');
            if(printBtn) {
                printBtn.addEventListener('click', () => {
                    openPrintReport(res, studentId);
                });
            }

            if (hasWrongAnswers) {
                const toggleBtn = tr.querySelector('.toggle-wrong-btn');
                toggleBtn.addEventListener('click', () => {
                    openPrintWrongAnswers(res, studentId);
                });
            }

            resultsBody.appendChild(tr);
        });

        const avg = results.length ? (totalScoreSum / results.length) : 0;
        if (pointMode === 'pct') {
            scoreDisplay.textContent = \\%\;
        } else {
            scoreDisplay.textContent = \\点\;
        }
    }

    function openPrintWrongAnswers(res, studentId) {
        if (!res.Wrong_Answers || res.Wrong_Answers.length === 0) {
            alert("この解答には誤答がありません。");
            return;
        }
        let tableRows = res.Wrong_Answers.map(wa => \
            <tr>
                <td style="text-align:center;">問\</td>
                <td style="color:#16a34a; font-weight:bold; text-align:center;">\</td>
                <td style="color:#dc2626; font-weight:bold; text-align:center;">\</td>
            </tr>
        \).join('');
        
        const win = window.open();
        if (win) {
            win.document.open();
            win.document.write(\
                <!DOCTYPE html>
                <html lang="ja">
                <head>
                    <meta charset="UTF-8">
                    <title>誤答リスト - \</title>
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
                        <h1>誤答リスト (学籍番号: \)</h1>
                        <table>
                            <thead>
                                <tr>
                                    <th>問題番号</th>
                                    <th>正答</th>
                                    <th>あなたの回答</th>
                                </tr>
                            </thead>
                            <tbody>
                                \
                            </tbody>
                        </table>
                    </div>
                    <script>
                        window.onload = function() {
                            setTimeout(function() { window.print(); }, 200);
                        };
                    </script>
                </body>
                </html>
            \);
            win.document.close();
        } else {
            alert("ポップアップがブロックされました。");
        }
    }

    function openPrintReport(res, studentId) {
        const hasWrongAnswers = res.Wrong_Answers && res.Wrong_Answers.length > 0;
        let wrongAnswersHtml = '';
        
        if (hasWrongAnswers) {
            const listItems = res.Wrong_Answers.map(wa => \
                <li><strong>問\</strong>: 正解は『<span style="color: #16a34a;">\</span>』ですが、あなたは『<span style="color: #dc2626;">\</span>』とマークしました。</li>
            \).join('');
            
            wrongAnswersHtml = \
                <div class="feedback-section">
                    <h3>❌ 誤答に関するフィードバック</h3>
                    <ul class="feedback-list">
                        \
                    </ul>
                </div>
            \;
        } else {
            wrongAnswersHtml = \
                <div class="feedback-section">
                    <h3>🎉 全問正解です！</h3>
                    <p>素晴らしい結果です。この調子で頑張りましょう。</p>
                </div>
            \;
        }
        
        const imgSrc = res.visual_feedback ? \<img src="\" class="print-img">\ : '<p>画像データなし</p>';
        
        const win = window.open();
        if (win) {
            win.document.open();
            win.document.write(\
                <!DOCTYPE html>
                <html lang="ja">
                <head>
                    <meta charset="UTF-8">
                    <title>採点レポート - \</title>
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
                    <div class="report-container">
                        <div class="header">
                            <div>
                                <h1>採点結果レポート</h1>
                                <p style="margin: 5px 0 0 0; font-size: 18px;">学籍番号: <strong>\</strong></p>
                            </div>
                            <div class="score-box">
                                <p class="score-text">得点</p>
                                <p class="score-value">\ <span style="font-size: 18px;">点</span></p>
                            </div>
                        </div>
                        \
                        <div class="img-container">
                            \
                        </div>
                    </div>
                    <script>
                        window.onload = function() {
                            setTimeout(function() { window.print(); }, 500);
                        };
                    </script>
                </body>
                </html>
            \);
            win.document.close();
        } else {
            alert("ポップアップがブロックされました。ブラウザの設定を確認してください。");
        }
    }

    // History Logic
    const showHistoryBtn = document.getElementById('show-history-btn');
    const closeHistoryBtn = document.getElementById('close-history-btn');
    const historyModal = document.getElementById('history-modal');
    const historyList = document.getElementById('history-list');

    if (showHistoryBtn) {
        showHistoryBtn.addEventListener('click', async () => {
            historyModal.style.display = 'flex';
            historyModal.classList.remove('hidden');
            historyList.innerHTML = '<li>読み込み中...</li>';
            
            try {
                const res = await fetch('/api/history');
                const data = await res.json();
                
                if (data.history && data.history.length > 0) {
                    historyList.innerHTML = data.history.map(h => `
                        <li style="padding: 10px; border-bottom: 1px solid #ccc; display: flex; justify-content: space-between; align-items: center;">
                            <div>
                                <strong>${h.date}</strong><br>
                                <span style="font-size: 12px; color: #666;">採点枚数: ${h.count}枚</span>
                            </div>
                            <button class="btn primary small load-history-btn" data-id="${h.id}">表示</button>
                        </li>
                    `).join('');
                    
                    document.querySelectorAll('.load-history-btn').forEach(btn => {
                        btn.addEventListener('click', async (e) => {
                            const id = e.target.getAttribute('data-id');
                            await loadHistory(id);
                        });
                    });
                } else {
                    historyList.innerHTML = '<li>履歴がありません</li>';
                }
            } catch (err) {
                console.error(err);
                historyList.innerHTML = '<li>履歴の取得に失敗しました</li>';
            }
        });
    }

    if (closeHistoryBtn) {
        closeHistoryBtn.addEventListener('click', () => {
            historyModal.style.display = 'none';
        });
    }

    async function loadHistory(id) {
        try {
            const res = await fetch(`/api/history/${id}`);
            const data = await res.json();
            if (data.results) {
                currentResults = data.results;
                renderResults(data.results);
                historyModal.style.display = 'none';
                alert(`過去の採点結果 (${data.date}) を読み込みました`);
            } else {
                alert('データの読み込みに失敗しました');
            }
        } catch (err) {
            console.error(err);
            alert('履歴の読み込みに失敗しました');
        }
    }

});