// Enhanced JavaScript for Mind Mendor
document.addEventListener('DOMContentLoaded', function() {
    // Initialize all components
    initAuthAnimations();
    initPasswordStrength();
    initRoleSelector();
    initFormValidation();
    initDashboardInteractions();
    initNavigation();
});

// Auth Page Functions
function initAuthAnimations() {
    // Add loading state to submit buttons
    const forms = document.querySelectorAll('.auth-form');
    forms.forEach(form => {
        form.addEventListener('submit', function(e) {
            const submitBtn = this.querySelector('.auth-submit-btn');
            if (submitBtn) {
                submitBtn.classList.add('loading');
                
                // Simulate loading for demo
                setTimeout(() => {
                    submitBtn.classList.remove('loading');
                }, 2000);
            }
        });
    });
}

function initPasswordStrength() {
    const passwordInput = document.getElementById('password');
    const strengthProgress = document.querySelector('.strength-progress');
    const strengthText = document.querySelector('.strength-text');
    
    if (passwordInput && strengthProgress) {
        passwordInput.addEventListener('input', function() {
            const password = this.value;
            const strength = calculatePasswordStrength(password);
            
            // Update progress bar
            strengthProgress.style.width = strength.percentage + '%';
            strengthProgress.style.background = strength.color;
            
            // Update text
            strengthText.textContent = strength.text;
            strengthText.style.color = strength.color;
        });
    }
}

function calculatePasswordStrength(password) {
    let strength = 0;
    
    // Length check
    if (password.length >= 8) strength++;
    // Mixed case check
    if (password.match(/[a-z]/) && password.match(/[A-Z]/)) strength++;
    // Numbers check
    if (password.match(/\d/)) strength++;
    // Special characters check
    if (password.match(/[^a-zA-Z\d]/)) strength++;
    
    const strengthData = [
        { percentage: 20, color: '#ff6b6b', text: 'Very Weak' },
        { percentage: 40, color: '#ff9e6b', text: 'Weak' },
        { percentage: 60, color: '#ffd93d', text: 'Medium' },
        { percentage: 80, color: '#42b883', text: 'Strong' },
        { percentage: 100, color: '#347a59', text: 'Very Strong' }
    ];
    
    return strengthData[strength] || strengthData[0];
}

function initRoleSelector() {
    const roleOptions = document.querySelectorAll('.role-option');
    const roleInput = document.getElementById('selectedRole');
    
    if (roleOptions.length && roleInput) {
        roleOptions.forEach(option => {
            option.addEventListener('click', function() {
                // Remove active class from all options
                roleOptions.forEach(opt => opt.classList.remove('active'));
                
                // Add active class to clicked option
                this.classList.add('active');
                
                // Update hidden input value
                roleInput.value = this.getAttribute('data-role');
            });
        });
    }
}

function initFormValidation() {
    const forms = document.querySelectorAll('.auth-form');
    forms.forEach(form => {
        form.addEventListener('submit', function(e) {
            let isValid = true;
            const inputs = this.querySelectorAll('input[required]');
            
            inputs.forEach(input => {
                if (!input.value.trim()) {
                    isValid = false;
                    showFieldError(input, 'This field is required');
                } else {
                    clearFieldError(input);
                }
            });
            
            // Password confirmation validation
            const password = document.getElementById('password');
            const confirmPassword = document.getElementById('confirmPassword');
            
            if (password && confirmPassword && password.value !== confirmPassword.value) {
                isValid = false;
                showFieldError(confirmPassword, 'Passwords do not match');
            }
            
            if (!isValid) {
                e.preventDefault();
                // Show error message
                const errorAlert = document.createElement('div');
                errorAlert.className = 'alert-message alert-error animated-alert';
                errorAlert.innerHTML = `
                    <div class="alert-content">
                        <i class="alert-icon fas fa-exclamation-triangle"></i>
                        <span class="alert-text">Please fix the errors above</span>
                    </div>
                    <div class="alert-progress"></div>
                `;
                this.prepend(errorAlert);
                
                // Remove error message after 5 seconds
                setTimeout(() => {
                    errorAlert.remove();
                }, 5000);
            }
        });
    });
}

function showFieldError(input, message) {
    let errorElement = input.parentNode.querySelector('.field-error');
    if (!errorElement) {
        errorElement = document.createElement('div');
        errorElement.className = 'field-error';
        input.parentNode.appendChild(errorElement);
    }
    errorElement.textContent = message;
    errorElement.style.color = '#ff6b6b';
    errorElement.style.fontSize = '0.8rem';
    errorElement.style.marginTop = '0.5rem';
}

function clearFieldError(input) {
    const errorElement = input.parentNode.querySelector('.field-error');
    if (errorElement) {
        errorElement.remove();
    }
}

// Password visibility toggle
function togglePassword(button) {
    const input = button.parentNode.querySelector('input');
    const icon = button.querySelector('i');
    
    if (input.type === 'password') {
        input.type = 'text';
        icon.className = 'fas fa-eye-slash';
    } else {
        input.type = 'password';
        icon.className = 'fas fa-eye';
    }
}

// Dashboard Functions
function initDashboardInteractions() {
    // Mood tracker functionality
    const moodOptions = document.querySelectorAll('.mood-option');
    moodOptions.forEach(option => {
        option.addEventListener('click', function() {
            moodOptions.forEach(opt => opt.classList.remove('active'));
            this.classList.add('active');
            
            const mood = this.getAttribute('data-mood');
            trackMood(mood);
        });
    });
    
    // Feature card interactions
    const featureCards = document.querySelectorAll('.feature-card');
    featureCards.forEach(card => {
        card.addEventListener('click', function() {
            if (!this.classList.contains('emergency')) {
                this.style.transform = 'translateY(-5px)';
                setTimeout(() => {
                    this.style.transform = 'translateY(0)';
                }, 200);
            }
        });
    });
    
    // Quick action buttons
    const quickActionBtns = document.querySelectorAll('.quick-action-btn');
    quickActionBtns.forEach(btn => {
        btn.addEventListener('click', function() {
            this.style.transform = 'scale(0.95)';
            setTimeout(() => {
                this.style.transform = 'scale(1)';
            }, 150);
        });
    });
}

function trackMood(mood) {
    const moods = {
        'excited': { text: 'Great! 😊', color: '#42b883' },
        'happy': { text: 'Good! 🙂', color: '#4ecdc4' },
        'neutral': { text: 'Okay 😐', color: '#ffd93d' },
        'sad': { text: 'Sad 😔', color: '#ff9e6b' },
        'stressed': { text: 'Stressed 😥', color: '#ff6b6b' }
    };
    
    const moodData = moods[mood];
    
    // Create notification
    const notification = document.createElement('div');
    notification.className = 'alert-message alert-success animated-alert';
    notification.style.borderLeftColor = moodData.color;
    notification.innerHTML = `
        <div class="alert-content">
            <i class="alert-icon fas fa-heart" style="color: ${moodData.color}"></i>
            <span class="alert-text">Mood recorded: ${moodData.text}</span>
        </div>
        <div class="alert-progress" style="background: ${moodData.color}"></div>
    `;
    
    // Add to page
    const container = document.querySelector('.welcome-content') || document.querySelector('.card-body');
    if (container) {
        container.prepend(notification);
        
        // Remove after 3 seconds
        setTimeout(() => {
            notification.remove();
        }, 3000);
    }
    
    // In a real app, you would send this to your backend
    console.log('Mood tracked:', mood, moodData.text);
}

// Navigation Functions
function initNavigation() {
    // Add active state to current page in navigation
    const currentPath = window.location.pathname;
    const navLinks = document.querySelectorAll('.navbar-nav .nav-link');
    
    navLinks.forEach(link => {
        if (link.getAttribute('href') === currentPath) {
            link.classList.add('active');
        }
    });
    
    // Smooth scrolling for anchor links
    document.querySelectorAll('a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function (e) {
            e.preventDefault();
            const target = document.querySelector(this.getAttribute('href'));
            if (target) {
                target.scrollIntoView({
                    behavior: 'smooth',
                    block: 'start'
                });
            }
        });
    });
}

// Utility Functions
const MindMendor = {
    // Show notification
    showNotification: function(message, type = 'info') {
        const alert = document.createElement('div');
        alert.className = `alert alert-${type} alert-dismissible fade show`;
        alert.innerHTML = `
            <i class="fas fa-${getIconForType(type)} me-2"></i>
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        const container = document.querySelector('.card-body') || document.querySelector('.content-area');
        if (container) {
            container.prepend(alert);
        }
    },
    
    // Format date
    formatDate: function(dateString) {
        const options = { 
            year: 'numeric', 
            month: 'long', 
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        };
        return new Date(dateString).toLocaleDateString(undefined, options);
    },
    
    // Check if user is on mobile
    isMobile: function() {
        return window.innerWidth <= 768;
    },
    
    // Add loading state to element
    setLoading: function(element, isLoading) {
        if (isLoading) {
            element.disabled = true;
            element.classList.add('loading');
        } else {
            element.disabled = false;
            element.classList.remove('loading');
        }
    }
};

// Helper functions
function getIconForType(type) {
    const icons = {
        'error': 'exclamation-triangle',
        'success': 'check-circle',
        'info': 'info-circle',
        'warning': 'exclamation-circle'
    };
    return icons[type] || 'info-circle';
}

// Auto-dismiss alerts
document.addEventListener('DOMContentLoaded', function() {
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(alert => {
        setTimeout(() => {
            if (alert && alert.parentNode) {
                const bsAlert = new bootstrap.Alert(alert);
                bsAlert.close();
            }
        }, 5000);
    });
});

// Export for global use
window.MindMendor = MindMendor;
window.togglePassword = togglePassword;