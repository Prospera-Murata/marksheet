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
            // Adds timestamp parameter to bypass browser caching
            window.open(`/static/model_answer.png?t=${new Date().getTime()}`, '_blank');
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

        // Simple CSV generation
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

    function renderResults(results) {
        resultsArea.classList.remove('hidden');
        countDisplay.textContent = results.length;

        const totalScore = results.reduce((sum, r) => sum + r.Score, 0);
        const avg = results.length ? (totalScore / results.length).toFixed(1) : 0;
        scoreDisplay.textContent = `${avg}%`;

        results.forEach(res => {
            const tr = document.createElement('tr');

            let scoreClass = 'score-mid';
            if (res.Score >= 80) scoreClass = 'score-high';
            if (res.Score < 50) scoreClass = 'score-low';

            const studentId = res.Detected_Data && res.Detected_Data.student_id && res.Detected_Data.student_id !== '??????' ? res.Detected_Data.student_id : '-';
            
            tr.innerHTML = `
                <td>${res.Filename}</td>
                <td><strong>${studentId}</strong></td>
                <td>${res.Pattern || '-'}</td>
                <td class="${scoreClass}"><strong>${res.Score.toFixed(1)}%</strong></td>
                <td>${res.Correct_Count} / ${res.Total_Questions}</td>
                <td>✅ 完了</td>
                <td>
                    <button class="btn secondary small view-details-btn">詳細</button>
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

            resultsBody.appendChild(tr);
        });
    }
});
