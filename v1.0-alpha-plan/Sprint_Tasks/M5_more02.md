Kiểm tra các mục này đã có chưa, nếu chưa thì xem xét, nếu hơi giống thì xem modify lại, hoặc tìm cách gộp lấy tối ưu nhất:

Sẽ có 2 phần lịch
-phần lịch trong quá khứ (mặc định các task finish đi qua thì sẽ xóa nên phần lịch này sẽ trống.)
-phần lịch hiện tại và tương lai

Nếu user chưa bấm xác nhận hoàn thành để biết task hoàn thành hay chưa, thì sẽ hiện thị task cell  này trong quá khứ với highlight đỏ hoặc màu khác (để user biết để xác nhận lại), và nếu mình bấm vào cell đó thì sẽ hiện ra 2 nút là hoàn thành hay chưa. Nếu rồi thì sẽ xóa task này đi, nếu chưa thì sẽ modify lại task này vào lịch hiện tại và tương lai. Nếu mà đưa task này vào lịch tương lai mà không đủ thời gian để hoàn thành deadline thì sao? bạn có ý kiến gì để xử lý case này.

Sẽ có một thanh bar ẩn ghi số lượng task chưa xác nhận đang được ẩn ở góc dưới trái. Nếu bấm "^", thì sẽ hiện lên các task, thoiừ lượng, thời điểm của task đó trong quá khứ mà chưa xác nhận, ta sẽ có thể bấm nút hoàn thành hay chưa hoàn thành cho task đó.




Kiểm tra các mục này đã có chưa, nếu chưa thì xem xét, nếu hơi giống thì xem modify lại, hoặc tìm cách gộp lấy tối ưu nhất:

Trong mục nhịp sinh học sẽ có một bộ bài test (bạn tự tạo các bộ câu hỏi trắc nghiệm cho app để hỏi user và từ đó có thể đánh giá, đoán được các bộ trọng số cần thiết cho app từ 5-7 câu). Sau khi hoàn thành, hoặc có nút skip tới cuối (chỉ dành cho user thực hiện ít nhất 1 lần bài test rồi) thì app sẽ hiện ra bảng tổng kết các trọng số (Nhưng hiện thị ra cho user thấy thì là dạng human language, ví dụ như Khung  giờ mood nhất chẳng hạn, ... sẽ hiện thị theo từng % hoặc các lựa chọn như sáng, trưa, tối, ...).  

Ngoài ra, mình cần 1 nút như nút thông báo đánh giá mỗi tuần 1 lần, nhưng cứ mỗi tuần thì nó chỉ +1 thông báo nhắc nhở thôi, nếu bấm vào nút đó sẽ hỏi 1 số câu hỏi cảm nhận của user, mục đính là để AI đánh giá lại xem có nên cập nhật lại trọng số sinh học nào cho user không. AI có thể dựa vào số task trong tuần vừa qua không hoàn thành ở khung giờ nào, hoặc thói quen hay hoàn thành lố giờ hoặc gì đó nữa để đưa ra kết luận cuối cùng. Bộ câu hỏi tầm 3-5 câu hỏi trắc nghiệm về cảm nhận thôi nhưng liên quan đến để cập nhật. Hoàn thành xong sẽ tổng hợp và đưa ra human language để báo cho user sẽ tăng hay giảm cái gì, như là "Mình thấy bạn năng suất ở buổi tối hơn". Đưa ra vài ý ngắn gọn như vậy và có thể design chữ cho dễ nhìn với user.
  


Đánh giá kết quả đã làmm ở M5_more01.md:

về 3 option tab hiện thị đang chưa đẹp với nhiều chữ với nội dung quá, thay vì viết cụ thể thứ mấy thứ mấy thì có thể rút gọn lại tổng quát, sự khác biệt giữa cả 3 hoặc bỏ luôn

Về tab trái phải khi làm thủ công, tôi muốn bên tab phải nó cũng hiện thị dạng các ô cell với độ cao cell tỉ lệ với thời lượng luôn.

Nhưng tôi đang có thắc mắc, vậy thì deadline của các ô đó coi như là ngày mấy? vì cần có deadline thì nếu những việc thêm sau đó muốn thay đổi lại vị trí mấy task kiểu vậy và đảm bảo trước deadline thì sao?

