def validate_application_data(data, app_type='activity'):
    """
    AI Validator: Provides instant feedback checking logic.
    Returns a dictionary with 'is_valid' boolean and 'errors' list.
    """
    errors = []
    
    if not data.get('activity_name') or len(data.get('activity_name', '').strip()) < 5:
        errors.append("AI Check: Activity/Event name seems too short or missing (min 5 characters).")
        
    if not data.get('date'):
        errors.append("AI Check: Date is required.")
        
    if not data.get('description') or len(data.get('description', '').split()) < 10:
        errors.append("AI Check: Description is too brief. Please provide more context (at least 10 words).")
    
    # Only validate points for activity type
    if app_type == 'activity':
        try:
            points_str = data.get('points_requested', '0')
            if not points_str:
                points_str = '0'
            points = int(points_str)
            if points <= 0:
                errors.append("AI Check: Points requested must be greater than 0.")
            elif points > 100:
                errors.append("AI Check: Unusually high points requested (>100). Please reconsider.")
        except ValueError:
            errors.append("AI Check: Points requested must be a valid number.")
        
    return {
        'is_valid': len(errors) == 0,
        'errors': errors
    }
