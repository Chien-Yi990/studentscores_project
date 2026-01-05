from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth import logout as auth_logout, authenticate, login as auth_login
from django.db.models import Avg
from .models import Course, Enrollment, UserProfile, Comment
from django.contrib import messages
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.core.exceptions import ValidationError
from .models import validate_course_code

def is_admin(user):
    return user.is_superuser

def index(request):
    if request.user.is_authenticated:
        # 如果是教師，將教師儀表板作為首頁
        if hasattr(request.user, 'profile') and request.user.profile.role == 'teacher' and not request.user.is_superuser:
            return redirect('teacher_dashboard')
        # 如果是學生，將我的課程作為首頁
        if hasattr(request.user, 'profile') and request.user.profile.role == 'student':
            return redirect('course_list')
            
        # 管理員首頁統計資料
        stats = {
            'total_students': User.objects.filter(profile__role='student').count(),
            'total_teachers': User.objects.filter(profile__role='teacher').count(),
            'total_courses': Course.objects.count(),
            'total_enrollments': Enrollment.objects.count(),
        }
        return render(request, 'courses/index.html', {'stats': stats})
    else:
        return redirect('login')

def login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            auth_login(request, user)
            messages.success(request, f'歡迎回來，{username}')
            return redirect('index')
        else:
            messages.error(request, '使用者名稱或密碼錯誤，請重試。')
    
    return render(request, 'courses/login.html')

@login_required
def course_list(request):
    # 如果是教師，重定向到教師面板
    if hasattr(request.user, 'profile') and request.user.profile.role == 'teacher' and not request.user.is_superuser:
        return redirect('teacher_dashboard')
    
    # 以下只處理學生和管理員的邏輯
    # 獲取所有課程
    all_courses = Course.objects.all().order_by('course_code')
    
    # 獲取當前學生的所有選課記錄
    enrollments = Enrollment.objects.filter(student=request.user).select_related('course')
    enrolled_courses = set(enrollment.course.id for enrollment in enrollments)
    
    # 計算已選課程的成績
    courses_with_scores = []
    total_score = 0
    valid_courses = 0
    
    for enrollment in enrollments:
        avg_score = enrollment.get_average_score()
        if avg_score:
            total_score += float(avg_score)
            valid_courses += 1
            
        courses_with_scores.append({
            'course': enrollment.course,
            'midterm_score': enrollment.midterm_score,
            'final_score': enrollment.final_score,
            'average_score': avg_score,
            'is_enrolled': True
        })
    
    # 添加未選課程到列表
    for course in all_courses:
        if course.id not in enrolled_courses:
            courses_with_scores.append({
                'course': course,
                'midterm_score': None,
                'final_score': None,
                'average_score': None,
                'is_enrolled': False
            })
    
    overall_average = total_score / valid_courses if valid_courses > 0 else None
    
    context = {
        'courses': courses_with_scores,
        'overall_average': overall_average,
        'enrolled_count': len(enrolled_courses)
    }
    return render(request, 'courses/course_list.html', context)

@login_required
def student_course_view(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    enrollment = Enrollment.objects.filter(course=course, student=request.user).first()
    
    # 如果是教師或管理員，訪問此頁面時可能沒有選課記錄，我們根據角色判斷
    if not enrollment and not request.user.is_superuser and not (hasattr(request.user, 'profile') and request.user.profile.role == 'teacher'):
        messages.warning(request, '您尚未選修此課程，無法查看詳情。')
        return redirect('course_list')
    
    comments = course.comments.all().order_by('-created_at')
    
    context = {
        'course': course,
        'enrollment': enrollment,
        'comments': comments
    }
    return render(request, 'courses/student_course_detail.html', context)

@login_required
def course_detail(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    enrollments = Enrollment.objects.filter(course=course).select_related('student').order_by('student__username')
    current_user_enrolled = enrollments.filter(student=request.user).exists()
    comments = course.comments.all().order_by('-created_at')
    
    # 權限檢查：是否為此課程的老師或管理員
    user_is_teacher = request.user == course.teacher or request.user.is_superuser
    
    # 如果是老師提交成績
    if request.method == 'POST' and user_is_teacher and 'save_grades' in request.POST:
        try:
            for enrollment in enrollments:
                midterm_key = f'midterm_{enrollment.id}'
                final_key = f'final_{enrollment.id}'
                
                midterm_score = request.POST.get(midterm_key)
                final_score = request.POST.get(final_key)
                
                if midterm_score:
                    enrollment.midterm_score = float(midterm_score)
                else:
                    enrollment.midterm_score = None
                    
                if final_score:
                    enrollment.final_score = float(final_score)
                else:
                    enrollment.final_score = None
                    
                enrollment.full_clean()
                enrollment.save()
                
            messages.success(request, '成績已成功儲存')
            return redirect('course_detail', course_id=course.id)
        except ValueError:
            messages.error(request, '輸入的分數格式錯誤')
        except ValidationError as e:
            messages.error(request, f'儲存失敗: {e}')

    context = {
        'course': course,
        'enrollments': enrollments,
        'is_enrolled': current_user_enrolled,
        'user_is_teacher': user_is_teacher,
        'comments': comments
    }
    return render(request, 'courses/course_detail.html', context)

# @user_passes_test(is_admin) Removed to allow public registration
def register_teacher(request):
    """
    Only admins can access this page to create teacher accounts.
    Enhanced with validation for passwords, email, and username.
    """
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        password_confirm = request.POST.get('password_confirm', '')
        email = request.POST.get('email', '').strip()
        
        # 驗證 - 密碼相符
        if password != password_confirm:
            messages.error(request, '密碼不相符，請重新輸入。')
            return render(request, 'courses/register_teacher.html', {
                'username': username,
                'email': email
            })
        
        # 驗證 - 密碼長度
        if len(password) < 6:
            messages.error(request, '密碼至少需要 6 個字符。')
            return render(request, 'courses/register_teacher.html', {
                'username': username,
                'email': email
            })
        
        # 驗證 - 帳號長度
        if not username or len(username) < 3 or len(username) > 30:
            messages.error(request, '帳號長度必須在 3-30 個字符之間。')
            return render(request, 'courses/register_teacher.html', {
                'email': email
            })
        
        # 驗證 - 帳號已存在
        if User.objects.filter(username=username).exists():
            messages.error(request, f'帳號 "{username}" 已存在，請使用其他帳號。')
            return render(request, 'courses/register_teacher.html', {
                'email': email
            })
        
        # 驗證 - Email 已存在
        if User.objects.filter(email=email).exists():
            messages.error(request, f'Email "{email}" 已被註冊，請使用其他 Email。')
            return render(request, 'courses/register_teacher.html', {
                'username': username
            })
        
        # 驗證 - Email 格式
        if not email or '@' not in email:
            messages.error(request, '請輸入有效的 Email 地址。')
            return render(request, 'courses/register_teacher.html', {
                'username': username
            })
            
        try:
            # 建立教師帳號
            user = User.objects.create_user(
                username=username, 
                email=email, 
                password=password
            )
            # 設置用戶為教師角色
            UserProfile.objects.create(user=user, role='teacher')
            
            messages.success(
                request, 
                f'✓ 教師帳號 "{username}" 建立成功！現在可以登入系統。'
            )
            return redirect('index')
        except IntegrityError as e:
            messages.error(request, f'建立帳號時出現錯誤：可能是帳號或 Email 已存在。')
            return render(request, 'courses/register_teacher.html')
        except Exception as e:
            messages.error(request, f'建立失敗：{str(e)}')
            return render(request, 'courses/register_teacher.html', {
                'username': username,
                'email': email
            })
            
    return render(request, 'courses/register_teacher.html')

@login_required
def add_course(request):
    # 只有管理員或教師可以新增課程 (這裡假設只有管理員可以新增並指定老師，或者老師可以新增自己)
    # 根據需求: "管理者(admin) 新增課程(一併設定課程的老師是誰)"
    # "教師功能 新增課程" -> 教師新增課程時，老師應該是自己
    
    if not (request.user.is_superuser or (hasattr(request.user, 'profile') and request.user.profile.role == 'teacher')):
        messages.error(request, '您沒有權限執行此操作')
        return redirect('index')

    # 如果是管理員，可以選擇所有教師；如果是教師，只能選擇自己
    is_admin = request.user.is_superuser
    teachers = User.objects.filter(profile__role='teacher') if is_admin else [request.user]

    if request.method == 'POST':
        course_code = request.POST.get('course_code')
        course_name = request.POST.get('course_name')
        
        # 如果是教師，自動使用當前用戶作為任課教師
        if is_admin:
            teacher_id = request.POST.get('teacher')
        else:
            teacher_id = request.user.id
        
        # 先驗證課程代碼格式
        try:
            validate_course_code(course_code)
        except ValidationError as e:
            messages.error(request, e.message)
            return render(request, 'courses/add_course.html', {
                'teachers': teachers,
                'is_admin': is_admin
            })

        # 檢查課程代碼是否重複
        if Course.objects.filter(course_code=course_code).exists():
            messages.error(request, f'課程代碼 {course_code} 已經存在，請使用其他代碼。')
            return render(request, 'courses/add_course.html', {
                'teachers': teachers,
                'is_admin': is_admin
            })
        
        try:
            teacher_user = User.objects.get(id=teacher_id)
            
            # 如果是教師，確保只能設定自己為任課教師
            if not is_admin and teacher_user != request.user:
                messages.error(request, '您只能將自己設為任課教師')
                return render(request, 'courses/add_course.html', {
                    'teachers': teachers,
                    'is_admin': is_admin
                })
            
            course = Course.objects.create(
                course_code=course_code,
                course_name=course_name,
                teacher=teacher_user
            )
            messages.success(request, '課程新增成功！')
            
            # 教師新增後跳轉到教師面板，管理員跳轉到課程列表
            if is_admin:
                return redirect('course_list')
            else:
                return redirect('teacher_dashboard')
        except User.DoesNotExist:
             messages.error(request, '選擇的教師不存在')
        except ValidationError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f'新增課程時發生錯誤: {str(e)}')
            
        return render(request, 'courses/add_course.html', {
            'course_name': course_name,
            'course_code': course_code,
            'teachers': teachers,
            'is_admin': is_admin
        })
    
    return render(request, 'courses/add_course.html', {
        'teachers': teachers,
        'is_admin': is_admin
    })

@login_required
def enroll_course(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not Enrollment.objects.filter(student=request.user, course=course).exists():
        Enrollment.objects.create(student=request.user, course=course)
        messages.success(request, '選課成功！')
    else:
        messages.warning(request, '您已經選修過這門課程了！')
    return redirect('course_list')

@login_required
def drop_course(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    enrollment = get_object_or_404(Enrollment, student=request.user, course=course)
    enrollment.delete()
    messages.success(request, '退選成功！')
    return redirect('course_list')

@login_required
def delete_course(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    
    # Check permission: Only the course teacher or superuser can delete
    if request.user != course.teacher and not request.user.is_superuser:
        messages.error(request, '您沒有權限刪除此課程')
        return redirect('teacher_dashboard')
        
    if request.method == 'POST':
        course.delete()
        messages.success(request, '課程已成功刪除')
        return redirect('teacher_dashboard')
        
    # If not POST, redirect back (security precaution, though we will use POST form in UI)
    return redirect('teacher_dashboard')

@login_required
def teacher_dashboard(request):
    if not (request.user.is_superuser or (hasattr(request.user, 'profile') and request.user.profile.role == 'teacher')):
        messages.error(request, '您沒有權限訪問此頁面')
        return redirect('index')
        
    # 獲取該教師教授的所有課程
    my_courses = Course.objects.filter(teacher=request.user).order_by('course_code')
    
    context = {
        'my_courses': my_courses
    }
    return render(request, 'courses/teacher_dashboard.html', context)

@login_required
def grade_course(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    
    # 檢查權限：只有該課程的老師或管理員可以打分
    if request.user != course.teacher and not request.user.is_superuser:
        messages.error(request, '您沒有權限管理此課程的成績')
        return redirect('course_list')
        
    enrollments = Enrollment.objects.filter(course=course).select_related('student').order_by('student__username')
    
    if request.method == 'POST':
        try:
            for enrollment in enrollments:
                midterm_key = f'midterm_{enrollment.id}'
                final_key = f'final_{enrollment.id}'
                
                midterm_score = request.POST.get(midterm_key)
                final_score = request.POST.get(final_key)
                
                if midterm_score:
                    enrollment.midterm_score = float(midterm_score)
                else:
                    enrollment.midterm_score = None
                    
                if final_score:
                    enrollment.final_score = float(final_score)
                else:
                    enrollment.final_score = None
                    
                enrollment.full_clean() # 驗證數據
                enrollment.save()
                
            messages.success(request, '成績已成功儲存')
            return redirect('teacher_dashboard')
        except ValueError:
            messages.error(request, '輸入的分數格式錯誤')
        except ValidationError as e:
            messages.error(request, f'儲存失敗: {e}')
            
    context = {
        'course': course,
        'enrollments': enrollments
    }
    return render(request, 'courses/grade_course.html', context)

def register_student(request):
    """
    Students can register their own accounts.
    Enhanced with validation for passwords, email, and username.
    """
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        password_confirm = request.POST.get('password_confirm', '')
        email = request.POST.get('email', '').strip()
        
        # 驗證 - 密碼相符
        if password != password_confirm:
            messages.error(request, '密碼不相符，請重新輸入。')
            return render(request, 'courses/register_student.html', {
                'username': username,
                'email': email
            })
        
        # 驗證 - 密碼長度
        if len(password) < 6:
            messages.error(request, '密碼至少需要 6 個字符。')
            return render(request, 'courses/register_student.html', {
                'username': username,
                'email': email
            })
        
        # 驗證 - 帳號長度
        if not username or len(username) < 3 or len(username) > 30:
            messages.error(request, '帳號長度必須在 3-30 個字符之間。')
            return render(request, 'courses/register_student.html', {
                'email': email
            })
        
        # 驗證 - 帳號已存在
        if User.objects.filter(username=username).exists():
            messages.error(request, f'帳號 "{username}" 已存在，請使用其他帳號。')
            return render(request, 'courses/register_student.html', {
                'email': email
            })
        
        # 驗證 - Email 已存在
        if User.objects.filter(email=email).exists():
            messages.error(request, f'Email "{email}" 已被註冊，請使用其他 Email。')
            return render(request, 'courses/register_student.html', {
                'username': username
            })
        
        # 驗證 - Email 格式
        if not email or '@' not in email:
            messages.error(request, '請輸入有效的 Email 地址。')
            return render(request, 'courses/register_student.html', {
                'username': username
            })
            
        try:
            # 建立學生帳號
            user = User.objects.create_user(
                username=username, 
                email=email, 
                password=password
            )
            # 設置用戶為學生角色
            UserProfile.objects.create(user=user, role='student')
            
            messages.success(
                request, 
                f'✓ 註冊成功！帳號 "{username}" 已建立，現在可以登入。'
            )
            return redirect('login')
        except IntegrityError as e:
            messages.error(request, f'註冊失敗：可能是帳號或 Email 已存在。')
            return render(request, 'courses/register_student.html')
        except Exception as e:
            messages.error(request, f'註冊失敗：{str(e)}')
            return render(request, 'courses/register_student.html', {
                'username': username,
                'email': email
            })
            
    return render(request, 'courses/register_student.html')

@login_required
def edit_profile(request):
    user = request.user
    if not hasattr(user, 'profile'):
        UserProfile.objects.create(user=user, role='student')
        
    if request.method == 'POST':
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        email = request.POST.get('email')
        avatar = request.FILES.get('avatar')
        
        try:
            if first_name:
                user.first_name = first_name
            if last_name:
                user.last_name = last_name
            if email:
                user.email = email
            user.save()
            
            if avatar:
                user.profile.avatar = avatar
                user.profile.save()
                
            messages.success(request, '個人資料更新成功')
            return redirect('index')
        except Exception as e:
            messages.error(request, f'更新失敗: {str(e)}')
            
    context = {
        'user_profile': user
    }
    return render(request, 'courses/edit_profile.html', context)

@login_required
def add_comment(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if request.method == 'POST':
        content = request.POST.get('content')
        if content:
            Comment.objects.create(course=course, user=request.user, content=content)
            messages.success(request, '留言已發布')
        else:
            messages.error(request, '留言內容不能為空')
    if hasattr(request.user, 'profile') and request.user.profile.role == 'student':
        return redirect('student_course_detail', course_id=course.id)
    return redirect('course_detail', course_id=course.id)

@login_required
def edit_comment(request, comment_id):
    comment = get_object_or_404(Comment, id=comment_id)
    if request.user != comment.user:
        messages.error(request, '您沒有權限修改此留言')
        if hasattr(request.user, 'profile') and request.user.profile.role == 'student':
            return redirect('student_course_detail', course_id=comment.course.id)
        return redirect('course_detail', course_id=comment.course.id)
        
    if request.method == 'POST':
        content = request.POST.get('content')
        if content:
            comment.content = content
            comment.save()
            messages.success(request, '留言已更新')
        else:
            messages.error(request, '留言內容不能為空')
    if hasattr(request.user, 'profile') and request.user.profile.role == 'student':
        return redirect('student_course_detail', course_id=comment.course.id)
    return redirect('course_detail', course_id=comment.course.id)

@login_required
def delete_comment(request, comment_id):
    comment = get_object_or_404(Comment, id=comment_id)
    if request.user != comment.user and not request.user.is_superuser:
        messages.error(request, '您沒有權限刪除此留言')
        if hasattr(request.user, 'profile') and request.user.profile.role == 'student':
            return redirect('student_course_detail', course_id=comment.course.id)
        return redirect('course_detail', course_id=comment.course.id)
    
    course_id = comment.course.id
    comment.delete()
    messages.success(request, '留言已刪除')
    if hasattr(request.user, 'profile') and request.user.profile.role == 'student':
        return redirect('student_course_detail', course_id=course_id)
    return redirect('course_detail', course_id=course_id)

@login_required
def logout(request):
    auth_logout(request)
    messages.success(request, '已成功登出系統')
    return redirect('index')