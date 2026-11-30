Khi chat với AI, khi AI đưa ra 1 suggest lịch trình cho user chọn, trung bình sẽ đưa ra 1-3 options để chọn. Tôi muốn format cho suggest này dạng:
    - Sẽ hiện thị ra cho người dùng 3 thẻ để người dùng có thể click vào. Khi click vào mỗi thẻ thì 1 tab nổi sẽ hiện lên. Nội dung tab mới đó đại khái sẽ visualize lịch trình nếu thêm task đó vào (lưu ý lịch hiện tại chưa thay đổi, phải chờ user bấm xác nhận). Trong tab đó sẽ hiện thị lịch ngắn gọn các cell (lịch có từ trước thì tô ô màu nhạt tùy theo theme, còn task hiện tại được thêm sẽ là được highlight thêm).
    - Nếu accept thì cập nhật vô lịch hiện tại, nếu không thì quay lại chatbot hiện tại.
    - Sau mỗi lần ra 1-3 options, sẽ hiện thêm 1 nút cuối mỗi lần chat thêm lịch đó để user bấm vào nếu thấy tự muốn chỉnh thủ công. Hoặc đề xuất user cho thêm 1-3 option khác.
    - Nếu người bấm thêm lịch thủ công thì sẽ có format sau:
        + Sẽ có 2 tab mới hiện lên, 1 tab trái (to 2/3) sẽ là lịch hiện tại ngắn gọn và tab bên phải (to 1/3) là list task cell cần thêm vào lịch và 1 khung chat phía dưới tab đó.
        + Tab bên phải có quyền cho user kéo thả vào tab trái để xếp lịch. 
        + Quy tắc là, mặc định viền các ô cell sẽ không được highlight, nếu ô nào được highlight thì ô đó sẽ là ô cố định, không được thay đổi khi đưa vào thuật toán xếp lịch. Nếu chuột phải vào cell đó sẽ chuyển qua lại giữa cell được highlight và không được highlight. Mặc định cell được kéo từ tab phải sẽ được highlight.
        + Ngoài ra, ở tab phải nếu chuột phải vào cell đó sẽ hiện thêm một số tool như là split task cell này thành nhiều cell nhỏ hơn, và user sẽ được quyền thay đổi thời lượng của task cell đó. Hoặc bôi đen nhiều ô cell và gộp thành 1 cell  mới với title mới được nhập.
        + Ngoài ra user có quyền kéo ngược lại từ cell bên tab trái qua tab phải để sắp xếp lại theo ý muốn.
        + Hoàn thành sẽ bấm save để cập nhật vô lịch hiện tại.  

Quy tắc lịch mới ở mục "Lịch trình Tuần", như ở trên, mặc định ban đầu các task cell sẽ có viền không được highlight, nếu user chuột phải vào sẽ highlight lên với ý nghĩa là thuật toán coi như các task này không được thay đổi. 
    - chatbot ở tab phải có thể dùng để thực hiện các tool với cell thay cho người dùng hoặc sắp task vào đúng vị trí, không còn dùng để suggest nữa.



Sẽ có 1 thanh process bar hiện thị % các task đã hoàn thành trong 1 ngày, luôn hiện ở trên cùng màn hình