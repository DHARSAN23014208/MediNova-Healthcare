/**
 * MEDINOVA — IMMERSIVE CLINICAL INTELLIGENCE
 * Live ECG Waveform Monitor & Telemetry Widget
 */

(function () {
    'use strict';

    function initEcgCanvases() {
        const canvases = document.querySelectorAll('.ecg-live-canvas');
        canvases.forEach(canvas => {
            if (canvas.dataset.ecgInitialized) return;
            canvas.dataset.ecgInitialized = 'true';

            const ctx = canvas.getContext('2d');
            let width = canvas.width = canvas.parentElement.clientWidth || 240;
            let height = canvas.height = canvas.parentElement.clientHeight || 48;

            let step = 0;
            const points = [];
            const maxPoints = Math.floor(width / 2);

            function generateEcgY(t) {
                const phase = t % 60;
                // Baseline with slight biological variance
                if (phase < 15) return 0;
                // P-wave
                if (phase >= 15 && phase < 22) {
                    return Math.sin((phase - 15) / 7 * Math.PI) * -6;
                }
                // PR segment
                if (phase >= 22 && phase < 28) return 0;
                // Q-wave
                if (phase >= 28 && phase < 30) return 4;
                // R-peak (sharp depolarization)
                if (phase >= 30 && phase < 34) {
                    return -26 + Math.random() * 2;
                }
                // S-wave
                if (phase >= 34 && phase < 37) return 8;
                // ST segment
                if (phase >= 37 && phase < 44) return 0;
                // T-wave (repolarization)
                if (phase >= 44 && phase < 54) {
                    return Math.sin((phase - 44) / 10 * Math.PI) * -8;
                }
                return 0;
            }

            function draw() {
                if (width !== canvas.parentElement.clientWidth && canvas.parentElement.clientWidth > 0) {
                    width = canvas.width = canvas.parentElement.clientWidth;
                    height = canvas.height = canvas.parentElement.clientHeight || 48;
                }

                step++;
                const yOffset = height / 2;
                const newY = yOffset + generateEcgY(step);

                points.push(newY);
                if (points.length > maxPoints) {
                    points.shift();
                }

                ctx.clearRect(0, 0, width, height);

                // Draw Electric Blue glowing line
                ctx.beginPath();
                ctx.strokeStyle = '#164CFF';
                ctx.lineWidth = 2.2;
                ctx.shadowColor = 'rgba(22, 76, 255, 0.8)';
                ctx.shadowBlur = 8;
                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';

                for (let i = 0; i < points.length; i++) {
                    const x = i * (width / maxPoints);
                    const y = points[i];
                    if (i === 0) ctx.moveTo(x, y);
                    else ctx.lineTo(x, y);
                }
                ctx.stroke();

                // Draw leading cursor dot
                if (points.length > 0) {
                    const lastX = (points.length - 1) * (width / maxPoints);
                    const lastY = points[points.length - 1];
                    ctx.beginPath();
                    ctx.arc(lastX, lastY, 3, 0, Math.PI * 2);
                    ctx.fillStyle = '#FFFFFF';
                    ctx.shadowColor = '#164CFF';
                    ctx.shadowBlur = 12;
                    ctx.fill();
                }

                requestAnimationFrame(draw);
            }

            requestAnimationFrame(draw);
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initEcgCanvases);
    } else {
        initEcgCanvases();
    }
})();
