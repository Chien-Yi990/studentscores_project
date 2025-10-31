from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db.models import Avg
from .models import Course, Enrollment
from django.contrib import messages

def index(request):
    return render(request, 'courses/index.html')

@login_required
def course_list(request):
    # 獲取所有課程，根據課程代碼排序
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
        'overall_average': overall_average
    }
    return render(request, 'courses/course_list.html', context)

@login_required
def course_detail(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    enrollments = Enrollment.objects.filter(course=course).select_related('student').order_by('student__username')
    current_user_enrolled = enrollments.filter(student=request.user).exists()
    
    context = {
        'course': course,
        'enrollments': enrollments,
        'is_enrolled': current_user_enrolled,
        'user_is_teacher': request.user.is_staff  # 添加教師身份判斷
    }
    return render(request, 'courses/course_detail.html', context)

from django.db import IntegrityError

from django.core.exceptions import ValidationError
from .models import validate_course_code

@login_required
def add_course(request):
    if request.method == 'POST':
        course_code = request.POST.get('course_code')
        course_name = request.POST.get('course_name')
        teacher = request.POST.get('teacher')
        
        # 先驗證課程代碼格式
        try:
            validate_course_code(course_code)
        except ValidationError as e:
            messages.error(request, e.message)
            return render(request, 'courses/add_course.html', {
                'course_name': course_name,
                'teacher': teacher,
                'course_code': course_code
            })

        # 檢查課程代碼是否重複
        if Course.objects.filter(course_code=course_code).exists():
            messages.error(request, f'課程代碼 {course_code} 已經存在，請使用其他代碼。')
            return render(request, 'courses/add_course.html', {
                'course_name': course_name,
                'teacher': teacher,
                'course_code': course_code
            })
        
        try:
            course = Course.objects.create(
                course_code=course_code,
                course_name=course_name,
                teacher=teacher
            )
            messages.success(request, '課程新增成功！')
            return redirect('course_list')
        except ValidationError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, '新增課程時發生錯誤。')
            
        return render(request, 'courses/add_course.html', {
            'course_name': course_name,
            'teacher': teacher,
            'course_code': course_code
        })
    
    return render(request, 'courses/add_course.html')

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