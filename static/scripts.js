// Image preview functionality
document.addEventListener('DOMContentLoaded', function() {
    // Image preview for file input
    const imageInput = document.getElementById('imageInput');
    const imagePreview = document.getElementById('imagePreview');
    
    if (imageInput && imagePreview) {
        imageInput.addEventListener('change', function(event) {
            const file = event.target.files[0];
            if (file) {
                const reader = new FileReader();
                reader.onload = function(e) {
                    imagePreview.src = e.target.result;
                    imagePreview.style.display = 'block';
                };
                reader.readAsDataURL(file);
            } else {
                imagePreview.style.display = 'none';
            }
        });
    }

    // Tooltip functionality
    initTooltips();
});

/* Image preview functions */
function previewImage(event) {
    const input = event.target;
    const preview = document.getElementById('imagePreview');
    
    if (input.files && input.files[0]) {
        const reader = new FileReader();
        reader.onload = function(e) {
            preview.src = e.target.result;
            preview.style.display = 'block';
        };
        reader.readAsDataURL(input.files[0]);
    }
}

function removeImage() {
    const preview = document.getElementById('imagePreview');
    const input = document.getElementById('imageInput');
    
    preview.style.display = 'none';
    preview.src = '';
    if (input) input.value = '';
}

/* Success notification function */
function showSuccess(message) {
    // Remove existing notifications
    const existingMsg = document.querySelector('.success-msg');
    if (existingMsg) {
        existingMsg.remove();
    }

    // Create new notification
    const successMsg = document.createElement('div');
    successMsg.className = 'success-msg';
    successMsg.textContent = message || 'Operation completed successfully!';
    
    document.body.appendChild(successMsg);

    // Remove after animation
    setTimeout(() => {
        if (successMsg.parentNode) {
            successMsg.remove();
        }
    }, 2500);
}

/* Tooltip functions */
function initTooltips() {
    const tooltipElements = document.querySelectorAll('[data-tooltip]');
    
    tooltipElements.forEach(element => {
        element.addEventListener('mouseenter', showTooltip);
        element.addEventListener('mouseleave', hideTooltip);
        element.addEventListener('mousemove', moveTooltip);
    });
}

function showTooltip(event) {
    const tooltipText = event.target.getAttribute('data-tooltip');
    if (!tooltipText) return;

    const tooltip = document.createElement('div');
    tooltip.className = 'tooltip';
    tooltip.textContent = tooltipText;
    tooltip.id = 'current-tooltip';
    
    document.body.appendChild(tooltip);
    positionTooltip(event);
}

function hideTooltip() {
    const tooltip = document.getElementById('current-tooltip');
    if (tooltip) {
        tooltip.remove();
    }
}

function moveTooltip(event) {
    positionTooltip(event);
}

function positionTooltip(event) {
    const tooltip = document.getElementById('current-tooltip');
    if (!tooltip) return;

    const x = event.clientX + 10;
    const y = event.clientY + 10;
    
    tooltip.style.left = x + 'px';
    tooltip.style.top = y + 'px';
}

/* Chat functionality */
async function sendChatMessage(message, isAudio = false) {
    try {
        let endpoint = '/chat';
        let options;

        if (isAudio) {
            // For audio uploads
            const formData = new FormData();
            formData.append('audio', message);
            
            options = {
                method: 'POST',
                body: formData
            };
        } else {
            // For text messages
            options = {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                },
                body: `text=${encodeURIComponent(message)}`
            };
        }

        console.log('Sending request to:', endpoint);
        
        const response = await fetch(endpoint, options);
        
        // Check if response is OK (status 200-299)
        if (!response.ok) {
            throw new Error(`Server error: ${response.status}`);
        }
        
        const data = await response.json();
        console.log('Server response:', data);
        return data;
        
    } catch (error) {
        console.error('Error communicating with server:', error);
        showError(`Failed to communicate with server: ${error.message}`);
        throw error;
    }
}

/* Error display function */
function showError(message) {
    // You can implement your own error display logic
    const errorDiv = document.getElementById('error-message') || createErrorDiv();
    errorDiv.textContent = message;
    errorDiv.style.display = 'block';
    
    // Auto-hide after 5 seconds
    setTimeout(() => {
        errorDiv.style.display = 'none';
    }, 5000);
}

function createErrorDiv() {
    const errorDiv = document.createElement('div');
    errorDiv.id = 'error-message';
    errorDiv.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        background: #e74c3c;
        color: white;
        padding: 12px 20px;
        border-radius: 5px;
        z-index: 10000;
        display: none;
    `;
    document.body.appendChild(errorDiv);
    return errorDiv;
}

// NEW - Use the correct endpoint with blueprint prefix
fetch('/chatbot/chat', {
    method: 'POST',
    headers: {
        'Content-Type': 'application/json',
    },
    body: JSON.stringify({
        message: userMessage
    })
})
.then(response => response.json())
.then(data => {
    // Handle response
})
.catch(error => {
    console.error('Error:', error);
});

// Example usage for your HTML:
// <input type="file" id="imageInput" onchange="previewImage(event)">
// <img id="imagePreview" style="display: none;">
// <button onclick="removeImage()">Remove Image</button>
// <button onclick="showSuccess('File uploaded successfully!')">Test Success</button>
// <span data-tooltip="This is a tooltip">Hover me</span>

// How to use the chat function:
// For text: sendChatMessage("Hello, how are you?")
// For audio: sendChatMessage(audioFile, true)