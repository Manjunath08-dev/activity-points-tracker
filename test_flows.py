import requests

BASE_URL = 'http://127.0.0.1:5000'

def run_tests():
    # Test Student Flow
    print("Testing Student Flow...")
    with requests.Session() as s:
        # 1. Login
        res = s.post(f"{BASE_URL}/login", data={'username':'student', 'password':'student123'})
        if "Student Dashboard" not in res.text:
            print("❌ Student login failed")
            return
        print("✅ Student login successful")
        
        # 2. Submit Auto-Approve Application
        res = s.post(f"{BASE_URL}/apply", data={
            'activity_name': 'Basic Event Participation',
            'date': '2026-03-25',
            'description': 'I attended this event and learned a lot about technology and programming patterns over the weekend.',
            'points_requested': '10'
        })
        if "auto-approved" not in res.text:
            print("❌ Basic application auto-approve failed")
            return
        print("✅ Auto-approve successful")

        # 3. Submit Flagged Application (< 50 points but edge case keyword)
        res = s.post(f"{BASE_URL}/apply", data={
            'activity_name': 'National Hackathon',
            'date': '2026-03-26',
            'description': 'I participated in the hackathon for 48 hours building an AI application and we won first place.',
            'points_requested': '40'
        })
        if "flagged for manual review" not in res.text:
            print("❌ Edge case flagging failed")
            return
        print("✅ Edge case flag successful")

    # Test Admin Flow
    print("\nTesting Admin Flow...")
    with requests.Session() as a:
        res = a.post(f"{BASE_URL}/login", data={'username':'admin', 'password':'admin123'})
        if "Admin Dashboard" not in res.text:
            print("❌ Admin login failed")
            return
        print("✅ Admin login successful")

        # Find the flagged application id
        # We know it's app id 2 since 1 was auto-approved
        res = a.post(f"{BASE_URL}/admin/review/2", data={
            'action': 'approve',
            'reason': 'Great project, fully verified.'
        })
        if "Application 2 approve" not in res.text and "Admin Dashboard" not in res.text:
            print("❌ Admin review failed")
            return
        print("✅ Admin manual approve successful")

    print("\n🎉 All tests passed successfully.")

if __name__ == '__main__':
    run_tests()
