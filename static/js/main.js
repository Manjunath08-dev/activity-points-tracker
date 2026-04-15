document.addEventListener('DOMContentLoaded', () => {
    // 1. Toast Notification Logic
    const toasts = document.querySelectorAll('.toast');
    toasts.forEach((toast, index) => {
        setTimeout(() => {
            toast.classList.add('show');
            toast.innerText = toast.dataset.message;
            
            // Auto hide after 4 seconds
            setTimeout(() => {
                toast.classList.remove('show');
            }, 4000);
        }, index * 300); // Staggered entrance
    });

    // 2. Real-time Form Validation (Mock AI)
    const form = document.getElementById('activityForm');
    if (form) {
        const activityName = document.getElementById('activity_name');
        const description = document.getElementById('description');
        const points = document.getElementById('points_requested');
        const submitBtn = document.getElementById('submitBtn');
        
        const fActivity = document.getElementById('feedback_activity');
        const fDesc = document.getElementById('feedback_description');
        const fPoints = document.getElementById('feedback_points');

        function validateForm() {
            let isValid = true;

            // Activity Name
            if (activityName.value) {
                if (activityName.value.length < 5) {
                    fActivity.innerText = 'AI Suggestion: Name is too short to be descriptive.';
                    fActivity.className = 'feedback-msg error show';
                    isValid = false;
                } else {
                    fActivity.innerText = 'Looks good!';
                    fActivity.className = 'feedback-msg success show';
                }
            } else {
                fActivity.className = 'feedback-msg';
            }

            // Description
            if (description.value) {
                const words = description.value.trim().split(/\s+/).filter(w => w.length > 0).length;
                if (words < 10) {
                    fDesc.innerText = `AI Suggestion: Too brief (${words}/10 words). Add more details.`;
                    fDesc.className = 'feedback-msg error show';
                    isValid = false;
                } else {
                    fDesc.innerText = 'Great description!';
                    fDesc.className = 'feedback-msg success show';
                }
            } else {
                fDesc.className = 'feedback-msg';
            }

            // Points
            if (points.value) {
                const p = parseInt(points.value);
                if (p <= 0) {
                    fPoints.innerText = 'Must be greater than 0.';
                    fPoints.className = 'feedback-msg error show';
                    isValid = false;
                } else if (p > 50) {
                    fPoints.innerText = 'High point request - will require manual review.';
                    fPoints.className = 'feedback-msg warning show';
                } else {
                    fPoints.innerText = 'Standard points request.';
                    fPoints.className = 'feedback-msg success show';
                }
            } else {
                fPoints.className = 'feedback-msg';
            }

            submitBtn.disabled = !isValid;
        }

        activityName.addEventListener('input', validateForm);
        description.addEventListener('input', validateForm);
        points.addEventListener('input', validateForm);
        
        // Initial run in case of pre-filled
        validateForm();
    }
});
